"""Image models: a prompt (and optional reference images) in, PNGs out.
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

Two engines, both outside code, both run under engine.sb (no network, writes
only in a temporary folder outside the projects; the profile cannot read
/Applications/MAMP/htdocs, so the engine works in the temp folder and the
pictures are moved into the job's folder afterwards):

- mflux (MLX, 4-bit community weights): Z-Image-Turbo, FLUX.2 Klein 4B and 9B.
  Klein with references runs mflux-generate-flux2-edit; Z-Image-Turbo has no
  reference mode (its --image-path is image-to-image).
- stable-diffusion.cpp (Metal): Qwen-Image 2.1, with its own VAE and the
  Qwen3-VL-8B text encoder; references need the encoder's vision projector.

Weights come from the local Hugging Face cache only (HF_HUB_OFFLINE=1).
First used in the image trial of 2026-11-14 (docs/trials/image-models.md).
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

from PIL import Image

HERE = Path(__file__).resolve().parent
HOME = Path.home()
HUB = HOME / ".cache/huggingface/hub"
MFLUX = Path(os.environ.get("FORGE_MFLUX_BIN", HOME / ".local/share/forge/mflux-venv/bin"))
SD_CLI = Path(os.environ.get("FORGE_SD_CLI", HOME / ".local/share/forge/sdcpp/src/build/bin/sd-cli"))
SHAPES = {"square": (1024, 1024), "wide": (1344, 768), "tall": (768, 1344), "small": (768, 768)}

# model -> how to run it; licence as read from the model card
MODELS = {
    "flux2-klein-4b": {"engine": "mflux", "repo": "flux2-klein-4b-mflux-q4", "cmd": "mflux-generate-flux2",
                       "edit": "mflux-generate-flux2-edit", "name": "FLUX.2 Klein 4B", "licence": "Apache 2.0"},
    "flux2-klein-9b": {"engine": "mflux", "repo": "flux2-klein-9b-mflux-q4", "cmd": "mflux-generate-flux2",
                       "edit": "mflux-generate-flux2-edit", "name": "FLUX.2 Klein 9B",
                       "licence": "FLUX non-commercial licence"},
    "z-image-turbo": {"engine": "mflux", "repo": "z-image-turbo-mflux-q4", "cmd": "mflux-generate-z-image-turbo",
                      "edit": None, "name": "Z-Image-Turbo", "licence": "Apache 2.0"},
    "qwen-image-2.1": {"engine": "sdcpp", "name": "Qwen-Image 2.1", "licence": "Qwen research licence (non-commercial)",
                       "weights": "models--unsloth--Qwen-Image-2.1-GGUF/snapshots/*/qwen-image-2.1-Q4_K_M.gguf"},
    # Turbo: same VAE and text encoder, a fixed 8-step schedule and no guidance pass (sd.cpp docs/models/qwen_image_2.1.md)
    "qwen-image-2.1-turbo": {"engine": "sdcpp", "name": "Qwen-Image 2.1 Turbo", "licence": "Qwen research licence (non-commercial)",
                             "weights": "models--unsloth--Qwen-Image-2.1-Turbo-GGUF/snapshots/*/qwen-image-2.1-turbo-Q4_K_M.gguf",
                             "turbo": True},
}


def say(line):
    print(line, file=sys.stderr, flush=True)


def cached(pattern):
    found = sorted(glob.glob(str(HUB / pattern)))
    if not found:
        raise SystemExit(f"not downloaded: {pattern} (add it on the Models download first)")
    return found[-1]


def flatten(src, dst):
    """References go in as RGB: transparent areas on mid grey, as the trial did."""
    im = Image.open(src).convert("RGBA")
    ground = Image.new("RGBA", im.size, (128, 128, 128, 255))
    ground.alpha_composite(im)
    ground.convert("RGB").save(dst)
    return dst


def engine_run(argv, work):
    """Run one engine command sandboxed, stream its log, return (exit code, peak GB)."""
    cmd = ["/usr/bin/time", "-l", "sandbox-exec", "-f", str(HERE / "engine.sb"),
           "-D", f"WORK={work}", "-D", f"HOME={HOME}", *argv]
    proc = subprocess.Popen(cmd, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            env={**os.environ, "HF_HUB_OFFLINE": "1"})
    tail = []
    for line in proc.stdout:
        line = line.rstrip()
        tail = (tail + [line])[-60:]
        shown = line.split("\r")[-1].strip()
        if shown and not re.match(r"^\s*\d+\s+[a-z ]+$", shown):   # skip /usr/bin/time's counters
            say(shown[-300:])
    proc.wait()
    text = "\n".join(tail)
    peak = re.search(r"(\d+)\s+peak memory footprint", text) or re.search(r"(\d+)\s+maximum resident", text)
    return proc.returncode, (round(int(peak.group(1)) / 1e9, 1) if peak else None)


def mflux_argv(spec, inputs, refs, out, seed, w, h):
    snap = cached(f"models--mflux-community--{spec['repo']}/snapshots/*")
    if refs and not spec["edit"]:
        raise SystemExit(f"{spec['name']} takes no reference images; use FLUX.2 Klein or Qwen-Image")
    argv = [str(MFLUX / (spec["edit"] if refs else spec["cmd"])), "--model", snap,
            "--base-model", spec["repo"].replace("-mflux-q4", ""), "--prompt", inputs["prompt"],
            "--width", str(w), "--height", str(h), "--seed", str(seed), "--output", str(out)]
    if refs:
        argv += ["--image-paths", *map(str, refs)]
    if inputs.get("steps"):
        argv += ["--steps", str(int(inputs["steps"]))]
    return argv


def sdcpp_argv(spec, inputs, refs, out, seed, w, h):
    argv = [str(SD_CLI),
            "--diffusion-model", cached(spec["weights"]),
            "--vae", cached("models--Comfy-Org--Qwen-Image-2.1/snapshots/*/vae/qwen_image_2.1_vae_bf16.safetensors"),
            "--llm", cached("models--Qwen--Qwen3-VL-8B-Instruct-GGUF/snapshots/*/Qwen3VL-8B-Instruct-Q4_K_M.gguf"),
            "-p", inputs["prompt"], "-W", str(w), "-H", str(h), "-s", str(seed),
            "--sampling-method", "euler", "-o", str(out)]
    if spec.get("turbo"):
        argv += ["--sigmas", "qwen-image-2.1-turbo", "--steps", "8", "--cfg-scale", "1.0"]
    else:
        argv += ["--steps", str(int(inputs.get("steps") or 20)), "--cfg-scale", "6.0"]
    if inputs.get("negative") and not spec.get("turbo"):
        argv += ["-n", inputs["negative"]]
    if refs:
        argv += ["--llm_vision",
                 cached("models--Qwen--Qwen3-VL-8B-Instruct-GGUF/snapshots/*/mmproj-Qwen3VL-8B-Instruct-F16.gguf")]
        for ref in refs:
            argv += ["-r", str(ref)]
    return argv


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    spec = MODELS[inputs["model"]]
    w, h = SHAPES[inputs.get("shape", "square")]
    first = int(inputs.get("seed", 7))
    work = Path(tempfile.mkdtemp(prefix="forge-image-"))
    try:
        refs = [flatten(inputs[k], work / f"ref{i}.png")
                for i, k in enumerate(("reference", "reference2"), 1) if inputs.get(k)]
        files, images = [], []
        for n in range(int(inputs.get("count", 1))):
            seed = first + n
            name = f"{inputs['model']}-{seed}.png"
            out = work / name
            argv = (mflux_argv(spec, inputs, refs, out, seed, w, h) if spec["engine"] == "mflux"
                    else sdcpp_argv(spec, inputs, refs, out, seed, w, h))
            say(f"{spec['name']}, seed {seed}, {w} x {h}" + (f", {len(refs)} reference(s)" if refs else ""))
            started = time.time()
            code, peak = engine_run(argv, work)
            if code != 0 or not out.exists():
                raise SystemExit(f"{spec['name']} stopped with exit code {code}")
            shutil.move(str(out), outdir / name)
            took = round(time.time() - started, 1)
            say(f"done in {took} s, peak {peak} GB")
            files.append(name)
            images.append({"file": name, "seed": seed, "seconds": took, "peak_gb": peak})
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print(json.dumps({"files": files, "data": {"model": spec["name"], "model_licence": spec["licence"],
                                                "engine": spec["engine"], "width": w, "height": h,
                                                "references": len(refs), "images": images}}))


main()
