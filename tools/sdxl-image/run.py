"""SDXL images: a prompt in, PNGs out. Reads {"inputs", "outdir"} on stdin
(see docs/PLUGINS.md). Weights come from the local Hugging Face cache only.

Modes (from rpgjs tools/art/sdxl.py and sdxl-control.py, where they were
tested on Neon Knights terrain):
- image: one picture per seed.
- seamless: every convolution pads circularly, so the picture wraps at its
  edges; a 2 x 2 repeat is written beside it to check the seams.
- structure: ControlNet Tile repaints our own structure image (enlarged 8 x,
  each art pixel an 8 px block) while its layout stays put; the result is cut
  back to the structure's size by each block's commonest colour.
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")   # never download in a job; weights must be cached

import numpy as np
import torch
from PIL import Image

BASE = "stabilityai/stable-diffusion-xl-base-1.0"
VAE = "madebyollin/sdxl-vae-fp16-fix"
LORA = "nerijs/pixel-art-xl"
PARTY = "pixelparty/pixel-party-xl"
CONTROL = "xinsir/controlnet-tile-sdxl-1.0"
SHAPES = {"square": (1024, 1024), "wide": (1216, 832), "tall": (832, 1216), "small": (768, 768)}
BLOCK = 8


def say(line):
    print(line, file=sys.stderr, flush=True)


def true_pixels(img, k=BLOCK):
    """Each k x k block becomes one pixel of its commonest colour."""
    a = np.array(img.convert("RGB"))
    h, w = a.shape[0] // k, a.shape[1] // k
    out = np.zeros((h, w, 3), np.uint8)
    for y in range(h):
        for x in range(w):
            block = a[y * k:(y + 1) * k, x * k:(x + 1) * k].reshape(-1, 3)
            colours, counts = np.unique(block, axis=0, return_counts=True)
            out[y, x] = colours[counts.argmax()]
    return Image.fromarray(out)


def load(style, mode, device):
    from diffusers import AutoencoderKL
    dtype = torch.float16
    extra = {"vae": AutoencoderKL.from_pretrained(VAE, torch_dtype=dtype)}
    if style == "pixel-party":
        from diffusers import UNet2DConditionModel
        extra["unet"] = UNet2DConditionModel.from_pretrained(PARTY, torch_dtype=dtype)
    if mode == "structure":
        from diffusers import ControlNetModel, StableDiffusionXLControlNetPipeline as Pipeline
        extra["controlnet"] = ControlNetModel.from_pretrained(CONTROL, torch_dtype=dtype)
    else:
        from diffusers import StableDiffusionXLPipeline as Pipeline
    pipe = Pipeline.from_pretrained(BASE, torch_dtype=dtype, variant="fp16", **extra).to(device)
    pipe.enable_attention_slicing()
    pipe.set_progress_bar_config(disable=True)
    if style == "pixel-lora":
        pipe.load_lora_weights(LORA, weight_name="pixel-art-xl.safetensors")
        pipe.fuse_lora(lora_scale=1.0)
    if mode in ("seamless", "structure"):
        for net in (pipe.unet, pipe.vae):
            for m in net.modules():
                if isinstance(m, torch.nn.Conv2d):
                    m.padding_mode = "circular"
    return pipe


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    mode, style = i.get("mode", "image"), i.get("style", "base")
    steps, seed, count = int(i.get("steps", 25)), int(i.get("seed", 7)), int(i.get("count", 1))
    call = {"prompt": i["prompt"], "negative_prompt": i.get("negative") or None, "num_inference_steps": steps}
    structure = None
    if mode == "structure":
        if not i.get("structure"):
            raise SystemExit("the structure mode needs a structure image")
        structure = Image.open(i["structure"]).convert("RGB")
        control = structure.resize((structure.width * BLOCK, structure.height * BLOCK), Image.NEAREST)
        if control.width * control.height > 1536 * 1536:
            raise SystemExit(f"structure too big: {structure.width} x {structure.height} px becomes "
                             f"{control.width} x {control.height} at 8 x; keep it under 192 x 192")
        call |= {"image": control, "controlnet_conditioning_scale": float(i.get("strength", 0.8)),
                 "width": control.width, "height": control.height}
    else:
        call["width"], call["height"] = SHAPES[i.get("shape", "square")]

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    started = time.time()
    say(f"loading SDXL ({style}, {mode}) on {device}")
    try:
        pipe = load(style, mode, device)
    except OSError as e:
        raise SystemExit(f"weights not in the local cache ({e}); download them once outside the job")
    say(f"loaded in {time.time() - started:.0f} s; drawing {count} image(s) at {call['width']} x {call['height']}, {steps} steps")

    files, made = [], time.time()
    for k in range(count):
        t = time.time()
        img = pipe(**call, generator=torch.Generator("cpu").manual_seed(seed + k)).images[0]
        name = f"image-{seed + k}.png"
        img.save(outdir / name)
        files.append(name)
        if mode == "structure":
            small = true_pixels(img).resize(structure.size, Image.NEAREST)
            small.save(outdir / f"image-{seed + k}-structure-size.png")
            files.append(f"image-{seed + k}-structure-size.png")
        elif i.get("pixels") == "8":
            true_pixels(img).save(outdir / f"image-{seed + k}-pixels.png")
            files.append(f"image-{seed + k}-pixels.png")
        if mode == "seamless":
            w, h = img.size
            grid = Image.new("RGB", (w * 2, h * 2))
            for x in (0, w):
                for y in (0, h):
                    grid.paste(img, (x, y))
            grid.resize((w, h), Image.LANCZOS).save(outdir / f"image-{seed + k}-repeat.png")
            files.append(f"image-{seed + k}-repeat.png")
        say(f"image {k + 1} of {count} (seed {seed + k}) in {time.time() - t:.0f} s")

    print(json.dumps({"files": files, "data": {
        "seeds": [seed + k for k in range(count)], "size": [call["width"], call["height"]],
        "style": style, "mode": mode, "steps": steps, "device": device,
        "load_seconds": round(made - started, 1), "seconds_per_image": round((time.time() - made) / count, 1)}}))


if __name__ == "__main__":
    main()
