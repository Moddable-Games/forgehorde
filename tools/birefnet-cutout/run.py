"""BiRefNet cut-out: an image in, the main object on transparency out, with no
clicks. Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

The model's code comes with its weights (trust_remote_code); it was read and
first run in a sandbox with no network before being added (2026-11-12).
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")   # weights and code from the local cache only

import numpy as np
import torch
from PIL import Image, ImageFilter
from torchvision import transforms

MODEL = "ZhengPeng7/BiRefNet"
SIZE = 1024   # the resolution BiRefNet was trained at


def say(line):
    print(line, file=sys.stderr, flush=True)


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    started = time.time()
    source = Image.open(i["image"]).convert("RGBA")
    seen = Image.new("RGBA", source.size, (128, 128, 128, 255))
    seen.alpha_composite(source)
    rgb = seen.convert("RGB")

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    say(f"{source.width} x {source.height} image; loading BiRefNet on {device}")
    from transformers import AutoModelForImageSegmentation
    model = AutoModelForImageSegmentation.from_pretrained(MODEL, trust_remote_code=True).to(device).eval()
    prep = transforms.Compose([transforms.Resize((SIZE, SIZE)), transforms.ToTensor(),
                               transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
    loaded = time.time()
    with torch.no_grad():
        dtype = next(model.parameters()).dtype   # the weights are stored in half precision
        pred = model(prep(rgb).unsqueeze(0).to(device, dtype))[-1].sigmoid().float().cpu()[0, 0]
    mask = Image.fromarray((pred.numpy() * 255).astype(np.uint8)).resize(source.size, Image.BILINEAR)
    m = np.array(mask).astype(np.float32) / 255

    if i.get("edge", "hard") == "hard":
        alpha = np.where(m >= float(i.get("threshold", 0.5)), 255, 0).astype(np.uint8)
    else:
        alpha = (m * 255).astype(np.uint8)
    alpha = np.minimum(alpha, np.array(source.getchannel("A")))   # never bring back what was already transparent
    out = source.copy()
    out.putalpha(Image.fromarray(alpha))
    box = out.getbbox() if i.get("trim", "trim") == "trim" else (0, 0, *source.size)
    if not box:
        raise SystemExit("the model found no foreground in this image")
    out.crop(box).save(outdir / "cutout.png")
    mask.crop(box).save(outdir / "mask.png")

    # Check: the cut-out over a dark checker with its outline in cyan.
    cut = out.crop(box)
    ground = Image.new("RGBA", cut.size, (40, 40, 48, 255))
    ground.alpha_composite(cut)
    a = cut.getchannel("A").point(lambda v: 255 if v > 127 else 0)
    ring = a.filter(ImageFilter.MaxFilter(3))
    edge = np.array(ring) > np.array(a)
    check = np.array(ground)
    check[edge] = (0, 220, 255, 255)
    Image.fromarray(check).save(outdir / "check.png")

    kept = float((alpha > 127).mean())
    print(json.dumps({"files": ["cutout.png", "mask.png", "check.png"], "data": {
        "size": list(cut.size), "box": list(box), "kept_share": round(kept, 3), "device": device,
        "load_seconds": round(loaded - started, 1), "seconds": round(time.time() - loaded, 1)}}))


if __name__ == "__main__":
    main()
