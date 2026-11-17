"""Video models: a prompt (and for Wan 2.2 TI2V 5B, an optional start picture) in, a WebM clip out.
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

stable-diffusion.cpp (sd-cli -M vid_gen, outside code) runs under the image
tool's sandbox profile (tools/image-models/engine.sb: no network, writes only
in a temporary folder outside the projects); the clip is moved into the job's
folder afterwards. Commands follow stable-diffusion.cpp's docs/models/wan.md
(commit 532d2c1). Weights come from the local Hugging Face
cache only.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
SANDBOX = HERE.parent / "image-models" / "engine.sb"
HOME = Path.home()
HUB = HOME / ".cache/huggingface/hub"
SD_CLI = Path(os.environ.get("FORGE_SD_CLI", HOME / ".local/share/forge/sdcpp/src/build/bin/sd-cli"))
TAE = Path(os.environ.get("FORGE_TAE_DIR", HOME / ".local/share/forge/tae"))   # TAEHV tiny decoders (MIT)
SHAPES = {"wide": (832, 480), "tall": (480, 832), "small": (640, 352), "square": (512, 512)}

# The negative prompt Wan's authors publish with the model (sd.cpp docs use it too).
WAN_NEGATIVE = ("色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，"
                "丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，静止不动的画面，"
                "杂乱的背景，三条腿，背景人很多，倒着走")
MODELS = {
    "wan22-ti2v-5b": {"name": "Wan 2.2 TI2V 5B", "fps": 24, "start_image": True, "tae": "taew2_2", "files": {
        "--diffusion-model": "models--QuantStack--Wan2.2-TI2V-5B-GGUF/snapshots/*/Wan2.2-TI2V-5B-Q4_K_M.gguf",
        "--vae": "models--Comfy-Org--Wan_2.2_ComfyUI_Repackaged/snapshots/*/split_files/vae/wan2.2_vae.safetensors",
        "--t5xxl": "models--city96--umt5-xxl-encoder-gguf/snapshots/*/umt5-xxl-encoder-Q4_K_M.gguf"},
        "args": ["--cfg-scale", "6.0", "--sampling-method", "euler", "--flow-shift", "3.0"]},
    "wan21-t2v-1.3b": {"name": "Wan 2.1 T2V 1.3B", "fps": 16, "start_image": False, "tae": "taew2_1", "files": {
        "--diffusion-model": "models--Comfy-Org--Wan_2.1_ComfyUI_repackaged/snapshots/*/split_files/diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors",
        "--vae": "models--Comfy-Org--Wan_2.1_ComfyUI_repackaged/snapshots/*/split_files/vae/wan_2.1_vae.safetensors",
        "--t5xxl": "models--city96--umt5-xxl-encoder-gguf/snapshots/*/umt5-xxl-encoder-Q4_K_M.gguf"},
        "args": ["--cfg-scale", "6.0", "--sampling-method", "euler", "--flow-shift", "3.0"]},
    # First and last frame (2026-11-17): the same picture at both ends makes a seamless loop.
    # Q3_K_M (8.6 GB): Q4 (10.3+ GB) would pass macOS's GPU limit of about 10.7 GB on 16 GB.
    "wan21-flf2v-14b": {"name": "Wan 2.1 FLF2V 14B", "fps": 16, "start_image": True, "end_image": True, "tae": "taew2_1", "files": {
        "--diffusion-model": "models--city96--Wan2.1-FLF2V-14B-720P-gguf/snapshots/*/wan2.1-flf2v-14b-720p-Q3_K_M.gguf",
        "--vae": "models--Comfy-Org--Wan_2.1_ComfyUI_repackaged/snapshots/*/split_files/vae/wan_2.1_vae.safetensors",
        "--t5xxl": "models--city96--umt5-xxl-encoder-gguf/snapshots/*/umt5-xxl-encoder-Q4_K_M.gguf",
        "--clip_vision": "models--Comfy-Org--Wan_2.1_ComfyUI_repackaged/snapshots/*/split_files/clip_vision/clip_vision_h.safetensors"},
        "args": ["--cfg-scale", "5.0", "--sampling-method", "euler", "--flow-shift", "3.0", "--offload-to-cpu"]},
}


def say(line):
    print(line, file=sys.stderr, flush=True)


def cached(pattern):
    found = sorted(glob.glob(str(HUB / pattern)))
    if not found:
        raise SystemExit(f"not downloaded: {pattern}")
    return found[-1]


def start_picture(src, dst, w, h):
    """The start frame at the clip's size: transparent areas on mid grey, cropped to fill."""
    im = Image.open(src).convert("RGBA")
    ground = Image.new("RGBA", im.size, (128, 128, 128, 255))
    ground.alpha_composite(im)
    ImageOps.fit(ground.convert("RGB"), (w, h), Image.LANCZOS).save(dst)
    return dst


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    spec = MODELS[inputs["model"]]
    w, h = SHAPES[inputs.get("shape", "wide")]
    frames, seed = int(inputs.get("frames", 33)), int(inputs.get("seed", 7))
    if inputs.get("image") and not spec["start_image"]:
        raise SystemExit(f"{spec['name']} makes video from text only; use Wan 2.2 TI2V 5B for a start picture")
    end = inputs.get("end", "none")
    if end != "none" and not spec.get("end_image"):
        raise SystemExit(f"{spec['name']} takes no end picture; use Wan 2.1 FLF2V 14B")
    if end != "none" and not inputs.get("image"):
        raise SystemExit("an end picture needs a start picture")
    prompt = inputs["prompt"]
    negative = inputs.get("negative") or WAN_NEGATIVE
    work = Path(tempfile.mkdtemp(prefix="forge-video-"))
    name = f"{inputs['model']}-{seed}.webm"
    try:
        argv = [str(SD_CLI), "-M", "vid_gen"]
        fast = inputs.get("decode", "fast") == "fast" and spec["tae"] is not None
        for flag, pattern in spec["files"].items():
            if flag == "--vae" and fast:
                # The full Wan VAEs need 13-16 GB of GPU memory to decode; with about 11 GB on a
                # 16 GB Mac they fall back to tiles of about 29 minutes each (2026-11-15).
                # sd.cpp's docs/models/taesd.md: replace --vae with the matching tiny decoder.
                tae = TAE / f"{spec['tae']}.safetensors"
                if not tae.exists():
                    raise SystemExit(f"tiny decoder missing: {tae}")
                argv += ["--taesd", str(tae)]
            else:
                argv += [flag, cached(pattern)]
        argv += ["-p", prompt, "-n", negative, *spec["args"], "-W", str(w), "-H", str(h),
                 "--video-frames", str(frames), "--fps", str(spec["fps"]), "-s", str(seed), "-o", str(work / name)]
        if inputs.get("steps"):
            argv += ["--steps", str(int(inputs["steps"]))]
        if inputs.get("image"):
            argv += ["-i", str(start_picture(inputs["image"], work / "start.png", w, h))]
        if end == "same":   # the loop closes on the picture it opened with
            argv += ["--end-img", str(work / "start.png")]
        elif end == "picture":
            if not inputs.get("end_image"):
                raise SystemExit("pick the end picture")
            argv += ["--end-img", str(start_picture(inputs["end_image"], work / "end.png", w, h))]
        say(f"{spec['name']}: {frames} frames at {w} x {h}, {spec['fps']} fps, seed {seed}, "
            + ("tiny decoder" if fast else "full decoder")
            + (", from a start picture" if inputs.get("image") else "")
            + ({"same": ", ending on it (a loop)", "picture": ", to an end picture"}.get(end, "")))
        started = time.time()
        proc = subprocess.Popen(["/usr/bin/time", "-l", "sandbox-exec", "-f", str(SANDBOX),
                                 "-D", f"WORK={work}", "-D", f"HOME={HOME}", *argv],
                                cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                env={**os.environ, "HF_HUB_OFFLINE": "1"})
        tail = []
        for line in proc.stdout:
            line = line.rstrip()
            tail = (tail + [line])[-60:]
            shown = line.split("\r")[-1].strip()
            if shown and not re.match(r"^\s*\d+\s+[a-z ]+$", shown):
                say(shown[-300:])
        proc.wait()
        if proc.returncode != 0 or not (work / name).exists():
            raise SystemExit(f"{spec['name']} stopped with exit code {proc.returncode}")
        text = "\n".join(tail)
        peak = re.search(r"(\d+)\s+peak memory footprint", text) or re.search(r"(\d+)\s+maximum resident", text)
        took = round(time.time() - started, 1)
        shutil.move(str(work / name), outdir / name)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    peak_gb = round(int(peak.group(1)) / 1e9, 1) if peak else None
    say(f"done in {took} s, peak {peak_gb} GB")
    print(json.dumps({"files": [name], "data": {
        "model": spec["name"], "model_licence": "Apache 2.0", "engine": "sdcpp", "width": w, "height": h,
        "frames": frames, "fps": spec["fps"], "seconds_of_video": round(frames / spec["fps"], 2),
        "start_picture": bool(inputs.get("image")), "end": end, "decoder": "TAEHV (MIT)" if fast else "full VAE",
        "images": [{"file": name, "seed": seed, "seconds": took, "peak_gb": peak_gb}]}}))


main()
