"""Layers for animation: See-through splits an anime character into named, inpainted layers.

Runs in its own environment (runtime "see-through": .cache/envs/see-through) on the clone in
.cache/envs/src/see-through, patched to use the Mac's GPU (.cache/envs/see-through-mps.patch).
Weights: layerdifforg/seethroughv0.0.2_layerdiff3d and layerdifforg/seethroughv0.0.1_marigold
(the official depth repo; the script's default points at a personal mirror).
"""
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT / ".cache" / "envs" / "src" / "see-through"
DEPTH_REPO = "layerdifforg/seethroughv0.0.1_marigold"


def say(text):
    print(text, file=sys.stderr, flush=True)


def prepare(src, dst, size, background):
    """Flatten transparency if asked and enlarge a small picture with Lanczos (the pipeline
    itself would stretch it linearly)."""
    im = Image.open(src)
    if im.mode in ("RGBA", "LA", "P") and background == "white":
        rgba = im.convert("RGBA")
        flat = Image.new("RGB", rgba.size, "white")
        flat.paste(rgba, (0, 0), rgba)
        im = flat
    elif im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGB")
    if max(im.size) < size:
        k = size / max(im.size)
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    im.save(dst)
    return im.size


def contact_sheet(folder, out, tile=240):
    """Every layer on a checkerboard with its name, the source and the reassembled picture first."""
    names = [p for p in sorted(folder.glob("*.png")) if not p.stem.endswith("_depth")]
    first = [folder / "src_img.png", folder / "reconstruction.png"]
    names = [p for p in first if p.exists()] + [p for p in names if p not in first]
    cols = 6
    rows = (len(names) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tile, rows * (tile + 20)), (34, 34, 34))
    draw = ImageDraw.Draw(sheet)
    check = Image.new("RGB", (tile, tile))
    for y in range(0, tile, 12):
        for x in range(0, tile, 12):
            check.paste((196, 196, 196) if (x // 12 + y // 12) % 2 else (150, 150, 150), (x, y, x + 12, y + 12))
    for i, p in enumerate(names):
        im = Image.open(p).convert("RGBA")
        im.thumbnail((tile, tile))
        cell = check.copy()
        cell.paste(im, ((tile - im.width) // 2, (tile - im.height) // 2), im)
        x, y = (i % cols) * tile, (i // cols) * (tile + 20)
        sheet.paste(cell, (x, y))
        draw.text((x + 5, y + tile + 4), p.stem, fill="white")
    sheet.save(out, quality=88)
    return len(names)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    size = int(inputs.get("resolution", "1024"))
    work = outdir / "work"
    work.mkdir(parents=True, exist_ok=True)
    src = work / "character.png"
    w, h = prepare(inputs["character"], src, size, inputs.get("background", "white"))
    say(f"Picture {w} x {h}, working at {size} px. Loading the models (this takes a while)...")

    cmd = [sys.executable, "inference/scripts/inference_psd.py", "--srcp", str(src), "--save_dir", str(work),
           "--save_to_psd", "--resolution", str(size), "--repo_id_depth", DEPTH_REPO,
           "--seed", str(int(inputs.get("seed", 42) or 42)), "--disable_progressbar"]
    if inputs.get("split") == "split":
        cmd.append("--tblr_split")
    t0 = time.time()
    env = dict(os.environ, SEETHROUGH_DTYPE=inputs.get("precision", "fp16"))   # read by the patched inference_utils.py
    proc = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        tail = "\n".join((proc.stderr or proc.stdout).strip().splitlines()[-12:])
        raise SystemExit(f"See-through stopped:\n{tail}")
    minutes = (time.time() - t0) / 60

    layers = work / "character"
    if not layers.is_dir():
        raise SystemExit("See-through finished without writing layers.")
    files = []
    for name in ("character.psd", "character_depth.psd"):
        if (work / name).exists():
            target = outdir / name.replace("character", "layers")
            (work / name).rename(target)
            files.append(target.name)
    count = contact_sheet(layers, outdir / "layers.jpg")
    if (layers / "reconstruction.png").exists():
        Image.open(layers / "reconstruction.png").save(outdir / "reconstruction.png")
    with zipfile.ZipFile(outdir / "layers.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(layers.iterdir()):
            z.write(p, p.name)
    found = [p.stem for p in layers.glob("*.png") if not p.stem.endswith("_depth")
             and p.stem not in ("src_img", "src_head", "reconstruction") and Image.open(p).convert("RGBA").getbbox()]
    say(f"{len(found)} layers with something in them, {minutes:.0f} min")
    print(json.dumps({"files": ["layers.jpg", "reconstruction.png"] + files + ["layers.zip"],
                      "data": {"layers": sorted(found), "size": size, "minutes": round(minutes, 1),
                               "model": "See-through v0.0.2", "model_licence": "code Apache 2.0, weights OpenRAIL++-M"}}))


if __name__ == "__main__":
    main()
