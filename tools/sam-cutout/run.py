"""SAM 2.1 cut-out: an image and clicks in, a transparent PNG, its mask and a
check image out. Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md)."""
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw
from transformers import Sam2Model, Sam2Processor

MODEL = "facebook/sam2.1-hiera-large"


def say(line):
    print(line, file=sys.stderr, flush=True)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    started = time.time()

    source = Image.open(inputs["image"]).convert("RGBA")
    # SAM sees transparent areas on mid grey (dark outlines vanish on black).
    seen = Image.new("RGBA", source.size, (128, 128, 128, 255))
    seen.alpha_composite(source)
    rgb = seen.convert("RGB")
    points = inputs["points"]
    say(f"{source.width} x {source.height} image, {sum(p[2] for p in points)} include and "
        f"{sum(1 - p[2] for p in points)} exclude clicks")

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    say(f"loading SAM 2.1 large on {device}")
    model = Sam2Model.from_pretrained(MODEL).to(device)
    processor = Sam2Processor.from_pretrained(MODEL)

    batch = processor(images=rgb, input_points=[[[[p[0], p[1]] for p in points]]],
                      input_labels=[[[int(p[2]) for p in points]]], return_tensors="pt").to(device)
    with torch.no_grad():
        out = model(**batch, multimask_output=True)
    masks = processor.post_process_masks(out.pred_masks.cpu(), batch["original_sizes"])[0][0].numpy() > 0
    scores = out.iou_scores[0, 0].cpu().numpy()
    areas = masks.reshape(3, -1).sum(1)
    pick = {"best": int(scores.argmax()), "largest": int(areas.argmax()), "smallest": int(areas.argmin())}[inputs.get("keep", "best")]
    mask = masks[pick]
    if source.mode == "RGBA":
        mask &= np.array(source)[:, :, 3] > 0   # never keep pixels that were transparent
    if not mask.any():
        raise SystemExit("SAM found nothing at those clicks: click on the object itself")
    say(f"mask {int(mask.sum())} px (guess {pick + 1} of 3, predicted quality {scores[pick]:.2f})")

    rgba = np.array(source)
    rgba[:, :, 3] = np.where(mask, rgba[:, :, 3], 0)
    cut = Image.fromarray(rgba)
    ys, xs = np.nonzero(mask)
    box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    if inputs.get("trim", "trim") == "trim":
        cut = cut.crop(box)
    cut.save(outdir / "cutout.png")
    Image.fromarray((mask * 255).astype(np.uint8)).save(outdir / "mask.png")

    # Check image: everything SAM left out dimmed, the clicks marked.
    check = rgb.convert("RGBA")
    shade = Image.new("RGBA", check.size, (10, 12, 20, 0))
    shade.putalpha(Image.fromarray((~mask * 185).astype(np.uint8)))
    check.alpha_composite(shade)
    draw = ImageDraw.Draw(check)
    r = max(6, round(min(check.size) / 70))
    for x, y, keep in points:
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(60, 200, 110) if keep else (230, 60, 60), outline=(255, 255, 255), width=2)
    check.convert("RGB").save(outdir / "check.png")

    print(json.dumps({"files": ["cutout.png", "check.png", "mask.png"],
                      "data": {"mask_px": int(mask.sum()), "box": list(box), "guess": pick + 1,
                               "predicted_quality": round(float(scores[pick]), 3),
                               "took_seconds": round(time.time() - started, 2)}}))


if __name__ == "__main__":
    main()
