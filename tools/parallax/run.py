"""Parallax: one picture into a moving depth scene, for the web and for video.
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

1. Depth (Depth Anything V2 Small, shared with the depth-map tool) and the cut
   into layers at natural depth breaks.
2. Each layer's hidden part painted in (scene.py), so moves show ground, not holes.
3. A looping camera move to MP4 (render.py): by layers, by per-pixel warp,
   or both side by side for comparison.
4. A web page (web/): the layers as WebP with scene.json; the pointer or a
   phone's tilt steers, idle drift otherwise. Open parallax.html from the
   job's outputs, or copy the folder anywhere static.
"""
import json
import math
import shutil
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "depth-map"))
sys.path.insert(0, str(HERE))
import depth    # noqa: E402
import render   # noqa: E402
import weather   # noqa: E402
import scene    # noqa: E402

FPS = 30
MAX_WIDTH = 1600


def say(line):
    print(line, file=sys.stderr, flush=True)


def _weather(rgb, sky, i, move, reach):
    """Weather over a warp frame (no layers to put fog behind: it goes on top)."""
    return rgb if sky is None else sky.draw(rgb, i, move[0] * reach, move[1] * reach)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    move, method = inputs.get("motion", "drift"), inputs.get("method", "layers")
    seconds, count = float(inputs.get("seconds", 6)), int(inputs.get("layers", 4))
    started = time.time()

    src = Image.open(inputs["image"]).convert("RGBA")
    if src.width > MAX_WIDTH:
        src = src.resize((MAX_WIDTH, round(src.height * MAX_WIDTH / src.width)), Image.LANCZOS)
    w, h = src.size
    reach = max(4, round(w * float(inputs.get("strength", 3)) / 100))   # px the nearest layer moves
    rgba = np.array(src)
    plate = None
    if inputs.get("plate"):
        pl = Image.open(inputs["plate"]).convert("RGB")
        if pl.size != Image.open(inputs["image"]).size:
            raise SystemExit("the clean plate must be the same size as the picture (the picture with something removed)")
        plate = np.array(pl.resize((w, h), Image.LANCZOS) if pl.size != (w, h) else pl)
    d, model, licence, device = depth.estimate(src, "small")
    d = depth.sharpen(d.astype(np.float32))
    t0 = time.time()
    split = (lambda dd, a: depth.three(dd, a)) if count == 3 else (lambda dd, a: depth.bands(dd, a, count))
    if plate is None:
        say(f"{model}: depth in {time.time() - started:.1f} s; {count} layers, move {reach} px")
        layers = scene.build(rgba, split(d, rgba[..., 3]), reach, haze_last=True)
    else:
        # With a clean plate (Mark, 2026-11-16): every layer behind the foreground is cut from
        # the plate's own depth and pixels, so the figure is in none of them (cut from the
        # picture, the knight's fringe sat in the far layers and was smeared into a smudge);
        # the figure joins the foreground, taken from the picture.
        plate_rgba = np.dstack([plate, rgba[..., 3]])
        dp = depth.sharpen(depth.estimate(Image.fromarray(plate_rgba), "small")[0].astype(np.float32))
        say(f"{model}: depth of the picture and of the clean plate in {time.time() - started:.1f} s; "
            f"{count} layers cut from the plate, move {reach} px")
        bands = split(dp, plate_rgba[..., 3])
        layers = scene.build(plate_rgba, bands, reach, haze_last=True)
        figure = scene.figure_cut(rgba[..., :3], plate, d, dp)
        layers[0]["rgba"] = scene.onto_front(layers[0]["rgba"], rgba[..., :3], figure, bands[0][0])
    say(f"layers filled in {time.time() - t0:.1f} s ({', '.join(str(l['filled']) for l in layers)} px painted)")
    near, far = layers[0]["nearness"], layers[-1]["nearness"]
    for layer in layers:
        layer["factor"] = round(render.factor(layer["nearness"], near, far), 3)

    # how far the frame must be cropped: the largest slide, plus the push's growth at the corner
    crop = render.crop_for(move, reach, w, h)

    files = []
    frames = round(seconds * FPS)
    t0 = time.time()
    sky = weather.make(inputs.get("weather", "none"), w, h, frames, seconds)
    if sky is not None:
        say(f"weather: {inputs['weather']}")
    if method in ("layers", "both"):
        render.write(outdir / "parallax-layers.mp4",
                     lambda i: render.frame_layers(layers, render.motion(move, i / frames), reach, w, h, sky, i), frames, w, h, FPS, crop)
        files.append("parallax-layers.mp4")
    if method in ("warp", "both"):
        f = render.factor(d, float(d.max()), float(d.min())).astype(np.float32)
        rgb = rgba[..., :3]
        render.write(outdir / "parallax-warp.mp4",
                     lambda i: _weather(render.frame_warp(rgb, f, (m := render.motion(move, i / frames)), reach, w, h), sky, i, m, reach), frames, w, h, FPS, crop)
        files.append("parallax-warp.mp4")
    say(f"{frames} frames per video in {time.time() - t0:.1f} s")

    # the web page: layers as WebP beside the page, scene.json for the script
    web = []
    for i, layer in enumerate(layers):
        name = f"layer-{i + 1}.webp"
        Image.fromarray(layer["rgba"], "RGBA").save(outdir / name, quality=90, method=5)
        web.append({"file": name, "factor": layer["factor"]})
    # the page shows the same view: layers enlarged by w / (w - 2 crop), "over" = the overhang a side
    (outdir / "scene.json").write_text(json.dumps({"width": w, "height": h, "reach": reach / w, "over": crop / (w - 2 * crop),
                                                   "motion": move, "seconds": seconds, "zoom": render.ZOOM,
                                                   "layers": web}, indent=1))
    for part in ("parallax.html", "parallax.css", "parallax.js"):
        shutil.copy(HERE / "web" / part, outdir / part)
    files += ["parallax.html", "parallax.css", "parallax.js", "scene.json"] + [l["file"] for l in web]

    took = round(time.time() - started, 1)
    say(f"done in {took} s")
    print(json.dumps({"files": files, "data": {
        "model": model, "model_licence": licence, "plate": plate is not None, "motion": move, "method": method, "layers": count,
        "width": w, "height": h, "move_px": reach, "seconds_of_video": seconds, "fps": FPS, "seconds": took,
        "factors": [l["factor"] for l in layers]}}))


main()
