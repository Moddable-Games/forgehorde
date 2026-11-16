"""Shared depth code for the depth-map and parallax tools: Depth Anything V2
through transformers on the Mac's GPU (MPS), and the cut into depth layers.
Small is Apache 2.0; Large is CC BY-NC 4.0 (comparison only).
"""
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")

import numpy as np
import torch
from PIL import Image

MODELS = {"small": ("depth-anything/Depth-Anything-V2-Small-hf", "Depth Anything V2 Small", "Apache 2.0"),
          "large": ("depth-anything/Depth-Anything-V2-Large-hf", "Depth Anything V2 Large", "CC BY-NC 4.0")}


def estimate(src, model="small"):
    """Relative depth of an RGBA picture, 0 far .. 1 near, at the picture's size.
    Returns (depth, model name, licence, device)."""
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    repo, name, licence = MODELS[model]
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    try:
        processor = AutoImageProcessor.from_pretrained(repo)
    except OSError:
        raise SystemExit(f"{name} is not downloaded yet (tools run offline). Fetch it once: "
                         f'POST /api/models/download {{"repo": "{repo}"}}, then run again.')
    net = AutoModelForDepthEstimation.from_pretrained(repo).to(device).eval()
    rgb = Image.new("RGB", src.size, (128, 128, 128))
    rgb.paste(src, mask=src.split()[3])
    with torch.no_grad():
        batch = processor(images=rgb, return_tensors="pt").to(device)
        pred = net(**batch).predicted_depth   # relative inverse depth: larger = nearer
        pred = torch.nn.functional.interpolate(pred[:, None], size=src.size[::-1], mode="bicubic", align_corners=False)[0, 0]
    d = pred.float().cpu().numpy()
    return (d - d.min()) / max(float(d.max() - d.min()), 1e-6), name, licence, device


def bands(d, alpha, count):
    """Depth layers cut at natural breaks: 1-D k-means on the depth values.
    (Equal pixel counts failed on the first test: a flat far background is one
    value, and the last layer came out empty.) Returns [(mask, centre)], nearest first."""
    values = d[alpha > 0] if (alpha > 0).any() else d.ravel()
    sample = np.random.default_rng(0).choice(values, size=min(200_000, values.size), replace=False)
    centres = np.quantile(sample, (np.arange(count) + 0.5) / count)
    for _ in range(30):
        nearest = np.abs(sample[:, None] - centres[None]).argmin(axis=1)
        centres = np.array([sample[nearest == k].mean() if (nearest == k).any() else centres[k] for k in range(count)])
    centres.sort()
    cuts = np.concatenate([[-1.0], (centres[1:] + centres[:-1]) / 2, [2.0]])   # far .. near
    out = []
    for i in range(count):   # nearest first
        lo, hi = cuts[count - i - 1], cuts[count - i]
        out.append(((d > lo) & (d <= hi), float(centres[count - i - 1])))
    return out


def three(d, alpha, sky_margin=0.015):
    """The three layers a scene reads as (Mark, 2026-11-16): the foreground (with whoever
    stands on it), the city or middle ground as a whole, and the sky with its haze and moon.
    Splitting the middle ground further overlapped and confused it. The sky is the depth of
    the top rows (the farthest thing in a landscape) plus a margin, so distant towers lost
    in smog go with the sky; the rest splits into foreground and middle at its natural break
    (1-D k-means, as bands()). Returns [(mask, centre)] nearest first, as bands()."""
    solid = alpha > 0
    top = d[: max(4, d.shape[0] // 20)][solid[: max(4, d.shape[0] // 20)]]
    sky_level = float(np.median(top)) if top.size else float(d[solid].min())
    sky = solid & (d <= sky_level + sky_margin)
    rest = solid & ~sky
    if rest.sum() < 100:
        return bands(d, alpha, 3)
    (near, near_c), (mid, mid_c) = bands(np.where(rest, d, -1.0), rest.astype(np.uint8), 2)
    return [(near & rest, near_c), (mid & rest, mid_c), (sky, float(np.median(d[sky])) if sky.any() else sky_level)]


def sharpen(d, size=9, edge=0.06):
    """Depth with hard edges: the model blends depth across a silhouette, so a
    fringe of pixels sits at an in-between depth and, cut into layers, slides
    on its own (ghost streaks beside the knight, first parallax test,
    2026-11-16). Where the local range is an edge (over `edge`), each pixel
    takes the nearer or the farther local value, whichever it is closer to."""
    import cv2
    kernel = np.ones((size, size), np.uint8)
    hi, lo = cv2.dilate(d, kernel), cv2.erode(d, kernel)
    snapped = np.where(d - lo < hi - d, lo, hi)
    return np.where(hi - lo > edge, snapped, d).astype(d.dtype)
