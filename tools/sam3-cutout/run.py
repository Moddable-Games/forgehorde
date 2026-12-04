"""SAM 3 cut-out by name: an image and a list of part names in, one transparent PNG and mask
per name (or per match), and a check sheet out. Reads {"inputs", "outdir"} on stdin
(see docs/PLUGINS.md). The model is downloaded once to .cache/models/sam3 (gated on Hugging
Face: access must be granted to the account whose token is used)."""
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw
from transformers import Sam3Model, Sam3Processor

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / ".cache" / "models" / "sam3"


def say(line):
    print(line, file=sys.stderr, flush=True)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "part"


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    started = time.time()
    if not (MODEL / "model.safetensors").exists():
        raise SystemExit(f"SAM 3 is not downloaded: needs {MODEL} (facebook/sam3, gated on Hugging Face).")

    names = [n.strip() for n in str(inputs.get("parts", "")).split(",") if n.strip()]
    if not names:
        raise SystemExit("Name at least one part, e.g. hair, shoe")
    threshold = float(inputs.get("threshold", 0.5))
    each = inputs.get("split", "together") == "each"
    trim = inputs.get("trim", "full") == "trim"

    source = Image.open(inputs["image"]).convert("RGBA")
    seen = Image.new("RGBA", source.size, (255, 255, 255, 255))   # SAM 3 sees transparency as white
    seen.alpha_composite(source)
    rgb = seen.convert("RGB")
    opaque = np.array(source)[:, :, 3] > 0

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    say(f"loading SAM 3 on {device}")
    model = Sam3Model.from_pretrained(MODEL).to(device).eval()
    processor = Sam3Processor.from_pretrained(MODEL)

    files, found, tiles = [], [], []
    for name in names:
        batch = processor(images=rgb, text=name, return_tensors="pt").to(device)
        with torch.no_grad():
            out = model(**batch)
        result = processor.post_process_instance_segmentation(
            out, threshold=threshold, mask_threshold=0.5, target_sizes=batch["original_sizes"].tolist())[0]
        masks = [m.cpu().numpy().astype(bool) & opaque for m in result["masks"]]
        scores = [round(float(s), 2) for s in result["scores"]]
        keep = [(m, s) for m, s in zip(masks, scores) if m.any()]
        say(f"{name}: {len(keep)} found" + (f" (confidence {', '.join(str(s) for _, s in keep)})" if keep else ""))
        if not keep:
            found.append({"part": name, "matches": 0})
            tiles.append((f"{name}: none", None))
            continue
        groups = [(f"{slug(name)}-{k + 1}", [m], [s]) for k, (m, s) in enumerate(keep)] if each and len(keep) > 1 \
            else [(slug(name), [m for m, _ in keep], [s for _, s in keep])]
        for stem, ms, ss in groups:
            if f"{stem}.png" in files:   # the same name typed twice
                stem = f"{stem}-{len(files)}"
            mask = np.logical_or.reduce(ms)
            rgba = np.array(source)
            rgba[:, :, 3] = np.where(mask, rgba[:, :, 3], 0)
            cut = Image.fromarray(rgba)
            ys, xs = np.nonzero(mask)
            box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
            if trim:
                cut = cut.crop(box)
            cut.save(outdir / f"{stem}.png")
            Image.fromarray((mask * 255).astype(np.uint8)).save(outdir / f"{stem}-mask.png")
            files += [f"{stem}.png", f"{stem}-mask.png"]
            found.append({"part": name, "file": f"{stem}.png", "matches": len(ms), "confidence": ss,
                          "box": list(box), "px": int(mask.sum())})
            tiles.append((f"{stem}: {len(ms)} at {', '.join(str(s) for s in ss)}", mask))

    # Check sheet: each part bright, the rest dimmed.
    size = 320
    scale = size / max(rgb.size)
    w, h = round(rgb.width * scale), round(rgb.height * scale)
    cols = min(4, len(tiles))
    sheet = Image.new("RGB", (cols * w, ((len(tiles) + cols - 1) // cols) * (h + 20)), (30, 30, 34))
    draw = ImageDraw.Draw(sheet)
    base = np.asarray(rgb).astype(float)
    for k, (label, mask) in enumerate(tiles):
        a = base.copy()
        dim = ~mask if mask is not None else np.ones(base.shape[:2], bool)
        a[dim] *= 0.25
        tile = Image.fromarray(a.astype(np.uint8)).resize((w, h), Image.LANCZOS)
        x, y = (k % cols) * w, (k // cols) * (h + 20)
        sheet.paste(tile, (x, y + 20))
        draw.text((x + 4, y + 4), label, fill="white")
    sheet.save(outdir / "check.jpg", quality=88)

    if not any(f.get("matches") for f in found):
        raise SystemExit("SAM 3 found none of those parts: try other words or a lower confidence")
    print(json.dumps({"files": ["check.jpg"] + files, "text": "; ".join(
        f"{f['part']}: {f['matches']}" for f in found if "file" in f or not f["matches"]),
        "data": {"parts": found, "threshold": threshold, "took_seconds": round(time.time() - started, 1)}}))


if __name__ == "__main__":
    main()
