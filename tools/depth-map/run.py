"""Depth map: a picture in, its depth out (near = bright), plus the picture cut
into depth layers (transparent PNGs, near to far) for parallax and elevation
tests. Depth Anything V2 through transformers on the Mac's GPU (MPS).
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

Small is Apache 2.0; Base and Large are CC BY-NC 4.0 (comparison only).
Weights from the local Hugging Face cache.
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")

import numpy as np
import torch
from PIL import Image
from transformers import AutoImageProcessor, AutoModelForDepthEstimation

MODELS = {"small": ("depth-anything/Depth-Anything-V2-Small-hf", "Depth Anything V2 Small", "Apache 2.0"),
          "large": ("depth-anything/Depth-Anything-V2-Large-hf", "Depth Anything V2 Large", "CC BY-NC 4.0")}


def say(line):
    print(line, file=sys.stderr, flush=True)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    repo, name, licence = MODELS[inputs.get("model", "small")]
    started = time.time()
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    processor = AutoImageProcessor.from_pretrained(repo)
    model = AutoModelForDepthEstimation.from_pretrained(repo).to(device).eval()
    src = Image.open(inputs["image"]).convert("RGBA")
    rgb = Image.new("RGB", src.size, (128, 128, 128))
    rgb.paste(src, mask=src.split()[3])
    with torch.no_grad():
        batch = processor(images=rgb, return_tensors="pt").to(device)
        pred = model(**batch).predicted_depth   # relative inverse depth: larger = nearer
        pred = torch.nn.functional.interpolate(pred[:, None], size=src.size[::-1], mode="bicubic", align_corners=False)[0, 0]
    d = pred.float().cpu().numpy()
    d = (d - d.min()) / max(float(d.max() - d.min()), 1e-6)   # 0 far .. 1 near
    Image.fromarray((d * 255).round().astype(np.uint8), "L").save(outdir / "depth.png")
    Image.fromarray((d * 65535).round().astype(np.uint16)).save(outdir / "depth16.png")
    files = ["depth.png", "depth16.png"]
    alpha = np.array(src.split()[3])
    bands = int(inputs.get("layers", 3))
    if bands > 1:
        # Cut at natural breaks: 1-D k-means on the depth values. (Equal pixel counts failed on
        # the first test: a flat far background is one value, and the last layer came out empty.)
        values = (d[alpha > 0] if (alpha > 0).any() else d.ravel())
        sample = np.random.default_rng(0).choice(values, size=min(200_000, values.size), replace=False)
        centres = np.quantile(sample, (np.arange(bands) + 0.5) / bands)
        for _ in range(30):
            nearest = np.abs(sample[:, None] - centres[None]).argmin(axis=1)
            centres = np.array([sample[nearest == k].mean() if (nearest == k).any() else centres[k] for k in range(bands)])
        centres.sort()
        cuts = np.concatenate([[-1.0], (centres[1:] + centres[:-1]) / 2, [2.0]])   # far .. near
        for i in range(bands):   # layer 1 = nearest
            lo, hi = cuts[bands - i - 1], cuts[bands - i]
            mask = (d > lo) & (d <= hi)
            layer = np.array(src).copy()
            layer[..., 3] = np.where(mask, alpha, 0)
            fname = f"layer-{i + 1}.png"
            Image.fromarray(layer, "RGBA").save(outdir / fname)
            files.append(fname)
    took = round(time.time() - started, 1)
    say(f"{name} on {device}: {src.size[0]} x {src.size[1]} in {took} s, {bands if bands > 1 else 0} layers")
    print(json.dumps({"files": files, "data": {"model": name, "model_licence": licence, "device": device,
                                               "width": src.size[0], "height": src.size[1], "layers": bands if bands > 1 else 0,
                                               "seconds": took}}))


main()
