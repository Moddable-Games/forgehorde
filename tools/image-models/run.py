"""Image models: a prompt (and optional reference images) in, PNGs out.
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

The engine, mflux (MLX, 4-bit community weights: Z-Image-Turbo, FLUX.2 Klein 4B
and 9B), is outside code and runs under engine.sb (no network, writes only in a
temporary folder outside the projects; the profile cannot read
/Applications/MAMP/htdocs, so it works in the temp folder and the pictures are
moved into the job's folder afterwards). Klein with references runs
mflux-generate-flux2-edit; Z-Image-Turbo has no reference mode (its
--image-path is image-to-image).

Qwen-Image 2.1 (stable-diffusion.cpp) was here until 2026-11-20: dark on our
prompts, 20-25 times slower than Klein and non-commercial, so it was removed.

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
}

# Style LoRAs for FLUX.2 Klein 4B. Kept outside the projects (~/.local/share/forge/loras)
# because the engine's sandbox cannot read them; each folder holds the model card it came
# with. `before` and `after` go round the prompt as the card asks. Pixel LoRA trial of
# 2026-11-24 (docs/trials/pixel-loras.md): adirik kept; PixelArtRedmond (SDXL), the
# Limbicnation sprite LoRA (noise in mflux) and the mndf map repaint were dropped.
LORAS = HOME / ".local/share/forge/loras"
STYLES = {
    # no trigger word: at the start or the end of the prompt the model painted "PXART4" onto
    # signs and as a signature; the LoRA is baked into the model either way
    "pixel-art": {"file": "pixel/adirik-klein4b/pixelart_lora.safetensors", "before": "", "after": "",
                  "name": "adirik pixel-art-lora-flux.2-klein-4B", "licence": "Apache 2.0 (bghira/free-to-use-pixelart)"},
}


def true_pixels(img, k):
    """Each k x k block becomes one pixel of its commonest colour (as the SDXL tool does)."""
    import numpy as np
    a = np.array(img.convert("RGB"))
    h, w = a.shape[0] // k, a.shape[1] // k
    out = np.zeros((h, w, 3), np.uint8)
    for y in range(h):
        for x in range(w):
            block = a[y * k:(y + 1) * k, x * k:(x + 1) * k].reshape(-1, 3)
            colours, counts = np.unique(block, axis=0, return_counts=True)
            out[y, x] = colours[counts.argmax()]
    return Image.fromarray(out)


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
        raise SystemExit(f"{spec['name']} takes no reference images; use FLUX.2 Klein")
    argv = [str(MFLUX / (spec["edit"] if refs else spec["cmd"])), "--model", snap,
            "--base-model", spec["repo"].replace("-mflux-q4", ""), "--prompt", inputs["prompt"],
            "--width", str(w), "--height", str(h), "--seed", str(seed), "--output", str(out)]
    if refs:
        argv += ["--image-paths", *map(str, refs)]
    if inputs.get("steps"):
        argv += ["--steps", str(int(inputs["steps"]))]
    style = STYLES.get(inputs.get("style") or "")
    if style:
        argv += ["--lora", str(LORAS / style["file"]), str(float(inputs.get("lora_scale") or 1.0))]
    return argv


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    spec = MODELS[inputs["model"]]
    style = STYLES.get(inputs.get("style") or "")
    if style:
        if inputs["model"] != "flux2-klein-4b":
            raise SystemExit("the style LoRAs are trained on FLUX.2 Klein 4B: pick that model")
        if not (LORAS / style["file"]).exists():
            raise SystemExit(f"not downloaded: {style['file']} (in {LORAS})")
        inputs = {**inputs, "prompt": style["before"] + inputs["prompt"].strip().rstrip(".") + style["after"]}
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
            argv = mflux_argv(spec, inputs, refs, out, seed, w, h)
            say(f"{spec['name']}, seed {seed}, {w} x {h}" + (f", {len(refs)} reference(s)" if refs else ""))
            started = time.time()
            code, peak = engine_run(argv, work)
            if code != 0 or not out.exists():
                raise SystemExit(f"{spec['name']} stopped with exit code {code}")
            shutil.move(str(out), outdir / name)
            files.append(name)
            if str(inputs.get("pixels") or "") in ("8", "16"):   # the true-pixel copy beside it
                k = int(inputs["pixels"])
                cut = f"{inputs['model']}-{seed}-pixels.png"
                true_pixels(Image.open(outdir / name), k).save(outdir / cut)
                files.append(cut)
            took = round(time.time() - started, 1)
            say(f"done in {took} s, peak {peak} GB")
            images.append({"file": name, "seed": seed, "seconds": took, "peak_gb": peak})
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print(json.dumps({"files": files, "data": {"model": spec["name"], "model_licence": spec["licence"],
                                                **({"style": style["name"], "style_licence": style["licence"],
                                                    "lora_scale": float(inputs.get("lora_scale") or 1.0),
                                                    "prompt_used": inputs["prompt"]} if style else {}),
                                                "engine": spec["engine"], "width": w, "height": h,
                                                "references": len(refs), "images": images}}))


main()
