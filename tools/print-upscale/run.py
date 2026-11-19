"""Print upscale: a picture enlarged 2 x or 4 x with new fine detail, for print pages that need
300 dpi. Reads {"inputs", "outdir"} on stdin (docs/PLUGINS.md); weights from the local cache.

The picture is enlarged smoothly (Lanczos), then repainted in overlapping 1024 px tiles by
SDXL with ControlNet Tile (img2img at low strength), so each tile gains detail while its
content stays put. Last, the result's broad colour (everything coarser than a few pixels) is
replaced by the enlarged original's, so nothing drifts: the model only adds the fine grain.
Transparent pictures (cut-outs) keep their alpha, enlarged smoothly.
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")

import cv2
import numpy as np
import torch
from PIL import Image

BASE = "stabilityai/stable-diffusion-xl-base-1.0"
VAE = "madebyollin/sdxl-vae-fp16-fix"
CONTROL = "xinsir/controlnet-tile-sdxl-1.0"
TILE, OVERLAP = 1024, 192
LONGEST = 8192       # longest side of the result
PROMPT = "highly detailed, sharp focus, crisp clean edges, fine texture, professional print quality"
NEGATIVE = "blurry, soft, noise, jpeg artifacts, watermark, text, oversharpened, halo"


def say(line):
    print(line, file=sys.stderr, flush=True)


def load(device):
    from diffusers import AutoencoderKL, ControlNetModel, StableDiffusionXLControlNetImg2ImgPipeline
    dtype = torch.float16
    pipe = StableDiffusionXLControlNetImg2ImgPipeline.from_pretrained(
        BASE, torch_dtype=dtype, variant="fp16",
        vae=AutoencoderKL.from_pretrained(VAE, torch_dtype=dtype),
        controlnet=ControlNetModel.from_pretrained(CONTROL, torch_dtype=dtype)).to(device)
    pipe.enable_attention_slicing()
    pipe.vae.enable_tiling()   # decoding a 1024 px tile in one go is the memory peak
    pipe.set_progress_bar_config(disable=True)
    return pipe


def starts(length, tile):
    """Tile start positions covering `length` with at least OVERLAP shared between tiles."""
    if length <= tile:
        return [0]
    n = int(np.ceil((length - OVERLAP) / (tile - OVERLAP)))
    return [round(k * (length - tile) / (n - 1)) for k in range(n)]


def feather(h, w):
    """Blend weights for one tile: 1 in the middle, falling to near 0 over the overlap."""
    ramp = lambda n: np.clip(np.minimum(np.arange(n) + 1, n - np.arange(n)) / OVERLAP, 0.02, 1)
    return np.outer(ramp(h), ramp(w)).astype(np.float32)[..., None]


def main():
    job = json.load(sys.stdin)
    i, out = job["inputs"], Path(job["outdir"])
    t0 = time.time()
    src = Image.open(i["image"])
    alpha = src.convert("RGBA").getchannel("A")
    if alpha.getextrema()[0] == 255:   # fully opaque: no alpha to carry
        alpha = None
    rgb = np.asarray(src.convert("RGB"))
    scale = float(i.get("scale", 2))
    k = min(scale, LONGEST / max(rgb.shape[:2]))
    W, H = int(rgb.shape[1] * k) // 8 * 8, int(rgb.shape[0] * k) // 8 * 8
    if k < 1.2:
        raise SystemExit(f"the picture is already {max(rgb.shape[:2])} px; the result is capped at {LONGEST} px")
    say(f"{rgb.shape[1]} x {rgb.shape[0]} -> {W} x {H}")
    if alpha is not None:   # colour under the transparent parts from the nearest opaque pixels, so tiles see no black
        hole = (np.asarray(alpha) < 128).astype(np.uint8)
        rgb = cv2.inpaint(rgb, hole, 3, cv2.INPAINT_TELEA) if hole.any() and not hole.all() else rgb
    smooth = cv2.resize(rgb, (W, H), interpolation=cv2.INTER_LANCZOS4)
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    say(f"SDXL + ControlNet Tile on {device}")
    pipe = load(device)
    tw, th = min(TILE, W), min(TILE, H)
    xs, ys = starts(W, tw), starts(H, th)
    total = np.zeros((H, W, 3), np.float32)
    weight = np.zeros((H, W, 1), np.float32)
    strength = float(i.get("detail", 0.35))
    gen = torch.Generator("cpu").manual_seed(int(i.get("seed", 1)))
    for n, (y, x) in enumerate([(y, x) for y in ys for x in xs]):
        tile = Image.fromarray(smooth[y:y + th, x:x + tw])
        say(f"tile {n + 1} of {len(xs) * len(ys)}")
        img = pipe(prompt=i.get("prompt") or PROMPT, negative_prompt=NEGATIVE, image=tile, control_image=tile,
                   strength=strength, num_inference_steps=int(i.get("steps", 30)), guidance_scale=5.0,
                   controlnet_conditioning_scale=1.0, width=tw, height=th, generator=gen).images[0]
        f = feather(th, tw)
        total[y:y + th, x:x + tw] += np.asarray(img.convert("RGB"), np.float32) * f
        weight[y:y + th, x:x + tw] += f
    painted = total / np.maximum(weight, 1e-6)
    # keep the original's broad colour; take only the fine detail from the model
    sigma = max(1.5, k * 0.9)
    base = smooth.astype(np.float32)
    result = cv2.GaussianBlur(base, (0, 0), sigma) + (painted - cv2.GaussianBlur(painted, (0, 0), sigma))
    result = Image.fromarray(np.clip(result, 0, 255).astype(np.uint8))
    files = []
    if alpha is not None:
        result.putalpha(alpha.resize((W, H), Image.LANCZOS))
    result.save(out / "upscaled.png")
    files.append("upscaled.png")
    # a side-by-side crop of the busiest part, at full size: smooth enlargement vs this
    edges = cv2.Laplacian(cv2.cvtColor(smooth, cv2.COLOR_RGB2GRAY), cv2.CV_32F)
    c = min(512, W, H)
    score = cv2.boxFilter(np.abs(edges), -1, (c, c))
    cy, cx = np.unravel_index(score.argmax(), score.shape)
    y0, x0 = int(np.clip(cy - c // 2, 0, H - c)), int(np.clip(cx - c // 2, 0, W - c))
    pair = np.concatenate([smooth[y0:y0 + c, x0:x0 + c], np.asarray(result.convert("RGB"))[y0:y0 + c, x0:x0 + c]], 1)
    Image.fromarray(pair).save(out / "compare.png")
    files.append("compare.png")
    print(json.dumps({"files": files, "data": {"width": W, "height": H, "scale": round(k, 3), "tiles": len(xs) * len(ys),
                                               "seconds": round(time.time() - t0, 1)}}))


if __name__ == "__main__":
    main()
