"""Sprite sheet: a character picture or a board of frames into a game-ready
sprite sheet. Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

Two ways in, one way out:
  animate  one front-facing character: cut out, shrunk to its true pixel size,
           animated from its own pixels (idle, walk, hop, hurt; animate.py).
           This is the baseline other animation tools and models are compared to.
  board    a picture holding several frames (from a model, another tool or by
           hand): split into frames in reading order, one shared palette and
           pixel size, aligned on the feet, one row.
  video    a clip (MP4 or WebM, e.g. from Video models): frames taken evenly
           across it, each cut from its own background, then as a board.
Out: sheet.png at true size, preview.gif and one GIF per action (enlarged by a
whole number on a dark ground), manifest.json (cell, pivot, rows, fps, palette)
and sprite.png (the cleaned single sprite or first frame).

Flow borrowed (ideas only, GPL-3.0 code not used) from velteyn/pixel-art-studio:
recover frames, foot-baseline alignment, one palette, pack with a manifest and GIF.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import animate  # noqa: E402
import pack  # noqa: E402
import sprite  # noqa: E402

FALLBACK_HEIGHT = 96   # sprite height when the art has no clear pixel grid


def say(line):
    print(line, file=sys.stderr, flush=True)


def scale_factor(pieces, height):
    """Source px per art px: from the asked sprite height, else the art's own pixel size."""
    tallest = max(p.shape[0] for p in pieces)
    if height:
        return tallest / height, f"asked height {height} px"
    found = sprite.pixel_size(max(pieces, key=lambda p: p.shape[0]))
    if found:
        return found, f"the art's own pixel size ({found:.1f} source px)"
    return tallest / FALLBACK_HEIGHT, f"no clear pixel grid, {FALLBACK_HEIGHT} px tall"


def video_frames(path, count):
    """count frames spread evenly across the clip (first and last included), as RGBA."""
    import imageio_ffmpeg
    reader = imageio_ffmpeg.read_frames(str(path))
    meta = next(reader)
    w, h = meta["size"]
    frames = [np.frombuffer(f, np.uint8).reshape(h, w, 3) for f in reader]
    picks = np.linspace(0, len(frames) - 1, min(count, len(frames))).round().astype(int)
    return [np.dstack([frames[i], np.full((h, w), 255, np.uint8)]) for i in picks]


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    started = time.time()
    mode = inputs.get("mode", "animate")
    height, colours, tol = int(inputs.get("height", 0)), int(inputs.get("colours", 32)), int(inputs.get("tolerance", 70))
    if mode == "video":
        if not inputs.get("video"):
            raise SystemExit("video mode needs a video")
        stills = video_frames(inputs["video"], int(inputs.get("frames", 8)))
        pieces = [sprite.crop(f, sprite.foreground(f, tol)) for f in stills]
        source = inputs["video"]
        say(f"video: {len(pieces)} frames taken from {stills[0].shape[1]} x {stills[0].shape[0]}")
    else:
        if not inputs.get("image"):
            raise SystemExit(f"{mode} mode needs a picture")
        rgba = np.array(Image.open(inputs["image"]).convert("RGBA"))
        mask = sprite.foreground(rgba, tol)
        pieces = pack.split_board(rgba, mask) if mode == "board" else [sprite.crop(rgba, mask)]
        source = inputs["image"]
        say(f"{mode}: {len(pieces)} figure(s) cut from a {rgba.shape[1]} x {rgba.shape[0]} picture")
    factor, why = scale_factor(pieces, height)
    palette = sprite.make_palette(pieces, colours)
    small = [sprite.pixelate(p, factor, palette) for p in pieces]
    say(f"shrunk by {factor:.2f} ({why}) to {small[0].shape[1]} x {small[0].shape[0]}, {len(palette)} colours")
    Image.fromarray(small[0]).save(outdir / "sprite.png")

    if mode in ("board", "video"):
        actions = {"frames": pack.align(small)}
        fps = {"frames": int(inputs.get("fps", 8))}
    else:
        wanted = [a.strip() for a in inputs.get("actions", "idle, walk, hop, hurt").split(",") if a.strip()]
        unknown = [a for a in wanted if a not in animate.ACTIONS]
        if unknown:
            raise SystemExit(f"unknown action(s) {', '.join(unknown)}; choose from {', '.join(animate.ACTIONS)}")
        actions = animate.baseline(small[0], wanted)
        fps = {a: animate.ACTIONS[a][1] for a in wanted}
    extra = {"source": Path(source).name, "mode": mode, "scale": round(factor, 3), "scale_from": why}
    files, zoom = pack.write(outdir, actions, fps, palette, extra)
    cell = next(iter(actions.values()))[0].shape
    took = round(time.time() - started, 1)
    say(f"sheet: {len(actions)} row(s) of {cell[1]} x {cell[0]} cells, previews at {zoom}x, {took} s")
    print(json.dumps({"files": files + ["sprite.png"], "data": {
        "model": {"animate": "Sprite sheet (baseline, no model)", "board": "Sprite sheet (board)", "video": "Sprite sheet (video)"}[mode],
        "cell": {"width": cell[1], "height": cell[0]}, "colours": len(palette), "scale": round(factor, 3),
        "scale_from": why, "actions": {a: len(f) for a, f in actions.items()}, "seconds": took}}))


main()
