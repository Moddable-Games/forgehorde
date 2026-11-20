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

Options added 2026-11-17 (the rooftop scenes B7 and C11):
- cut "ledge": the ground at the bottom is the foreground, a flat skyline splits
  middle and sky (ledge.py);
- under "klein": what the foreground hides is painted by FLUX.2 Klein (magenta
  over the foreground, "carry the scene on below"), not Telea; the run then
  waits for the heavy lane;
- figure: a clip of a character standing still on a green screen (Video models),
  keyed, looped forwards and back and stood where the figure_at click is
  (figure.py); it moves with the foreground, and on the web page it is an
  animated WebP layer.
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
import ledge    # noqa: E402
import figure as fig   # noqa: E402
import klein    # noqa: E402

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
    reach = max(4, round(w * float(inputs.get("strength", 2)) / 100))   # px the nearest layer moves
    rgba = np.array(src)
    plate = None
    if inputs.get("plate"):
        pl = Image.open(inputs["plate"]).convert("RGB")
        if pl.size != Image.open(inputs["image"]).size:
            raise SystemExit("the clean plate must be the same size as the picture (the picture with something removed)")
        plate = np.array(pl.resize((w, h), Image.LANCZOS) if pl.size != (w, h) else pl)
    d_raw, model, licence, device = depth.estimate(src, "small")
    d_raw = d_raw.astype(np.float32)
    d = depth.sharpen(d_raw)
    t0 = time.time()
    cut, under_mode = inputs.get("cut", "depth"), inputs.get("under", "telea")
    split = (lambda dd, a: depth.three(dd, a)) if count == 3 else (lambda dd, a: depth.bands(dd, a, count))
    base_rgba = rgba if plate is None else np.dstack([plate, rgba[..., 3]])
    if plate is None:
        say(f"{model}: depth in {time.time() - started:.1f} s; move {reach} px")
        dp_raw, dp = d_raw, d
    else:
        # With a clean plate (Mark, 2026-11-16): every layer behind the foreground is cut from
        # the plate's own depth and pixels, so the figure is in none of them (cut from the
        # picture, the knight's fringe sat in the far layers and was smeared into a smudge);
        # the figure joins the foreground, taken from the picture.
        dp_raw = depth.estimate(Image.fromarray(base_rgba), "small")[0].astype(np.float32)
        dp = depth.sharpen(dp_raw)
        say(f"{model}: depth of the picture and of the clean plate in {time.time() - started:.1f} s; move {reach} px")
    under_pic = None
    if cut == "ledge":
        edge = ledge.edge_of(dp_raw)
        if under_mode in ("klein", "klein-each"):   # one ground layer: the same single fill
            painted = klein.edit(ledge.magenta_under(base_rgba[..., :3], edge),
                                 inputs.get("under_prompt") or ledge.UNDER_PROMPT, say=say)
            under_pic, left = ledge.blend_under(base_rgba[..., :3], painted, edge)
            if left:
                say(f"Klein left {left} px of magenta: painted out")
        layers = ledge.build(base_rgba[..., :3], dp_raw, edge, under_pic)
        front_own = layers[0]["rgba"][..., 3] > 127
        say(f"ledge cut: ground from row {int(edge.min())}, flat skyline, 3 layers")
    else:
        bands = split(dp, base_rgba[..., 3])
        unders = {}
        if under_mode in ("klein", "klein-each"):
            prompt = inputs.get("under_prompt") or ("Fill the flat magenta area with what is behind it, matching the scene "
                                                    "around it, with nothing in front. Keep everything that is not magenta exactly as it is: "
                                                    "same camera, framing and lighting. No magenta left.")
            # "klein": what the front layer hides (the second layer). "klein-each": every layer
            # but the farthest (sky, filled with haze) gets its own fill of what all nearer
            # layers hide (trial 2026-11-16: Klein fills solid areas well, large holes poorly).
            # Chained (2026-11-20): one fill asked for everything nearer at once came back a flat
            # mauve wash (hole too large); each fill now starts from the previous one, so it
            # only paints the next band.
            last = 2 if under_mode == "klein" else max(2, len(bands) - 1)
            start = base_rgba[..., :3]
            for i in range(1, last):
                hole = bands[i - 1][0]
                magenta = start.copy()
                magenta[hole] = (255, 0, 255)
                say(f"Klein fill for layer {i + 1} of {len(bands)}")
                unders[i], left = klein.clean_magenta(klein.edit(magenta, prompt, say=say), hole)
                start = unders[i]
                if left:
                    say(f"Klein left {left} px of magenta: painted out")
            under_pic = unders.get(1)
        layers = scene.build(base_rgba, bands, reach, haze_last=True, under=unders or None)
        front_own = bands[0][0]
        say(f"{count} layers")
    if plate is not None:
        figure_mask = scene.figure_cut(rgba[..., :3], plate, d, dp)
        layers[0]["rgba"] = scene.onto_front(layers[0]["rgba"], rgba[..., :3], figure_mask, front_own)
    say(f"layers filled in {time.time() - t0:.1f} s ({', '.join(str(l['filled']) for l in layers)} px painted)")
    near, far = layers[0]["nearness"], layers[-1]["nearness"]
    for layer in layers:
        layer["factor"] = round(render.factor(layer["nearness"], near, far), 3)

    # how far the frame must be cropped: the largest slide, plus the push's growth at the corner
    crop = render.crop_for(move, reach, w, h)

    files = []
    frames = round(seconds * FPS)

    # the figure: keyed loop stood on the foreground, a whole number of cycles per camera loop
    figure, cycles = None, 0
    if inputs.get("figure"):
        if not inputs.get("figure_at"):
            raise SystemExit("click where the figure's feet stand (Figure's place)")
        fx, fy = inputs["figure_at"][0][:2]
        k = w / Image.open(inputs["image"]).width
        clip, clip_fps = fig.read(inputs["figure"])
        figure = fig.stand(fig.loop(fig.key(clip)), layers[0]["rgba"][..., :3], (round(fx * k), round(fy * k)),
                           round(h * float(inputs.get("figure_height", 55)) / 100),
                           reflection=float(inputs.get("figure_reflection", 0.3)), mirror=inputs.get("figure_mirror") == "yes")
        clip_fps *= float(inputs.get("figure_speed", 0.67))
        cycles = max(1, round(seconds / (len(figure) / clip_fps)))
        say(f"figure: {len(clip)} frames keyed, looped to {len(figure)}, {cycles} cycle(s) per {seconds:g} s loop")
    ground = layers[0]["rgba"]
    fronts = {}

    def front(i):
        """The foreground layer at video frame i, with the figure's frame drawn on."""
        if figure is None:
            return ground
        j = int(i / frames * cycles * len(figure)) % len(figure)
        if j not in fronts:
            f = figure[j].astype(np.float32)
            a = f[..., 3:4] / 255
            g = ground.astype(np.float32)
            rgb = f[..., :3] * a + g[..., :3] * (1 - a)
            fronts[j] = np.dstack([rgb, np.maximum(g[..., 3], f[..., 3])]).round().astype(np.uint8)
        return fronts[j]

    def at(i):
        return [{**layers[0], "rgba": front(i)}] + layers[1:]

    t0 = time.time()
    floor = weather.floor_of(layers[0]["rgba"][..., 3])   # fog thickest where the ground starts
    sky = weather.make(inputs.get("weather", "none"), w, h, frames, seconds, floor=floor)
    if sky is not None:
        say(f"weather: {inputs['weather']}")
    if method in ("layers", "both"):
        render.write(outdir / "parallax-layers.mp4",
                     lambda i: render.frame_layers(at(i), render.motion(move, i / frames), reach, w, h, sky, i), frames, w, h, FPS, crop)
        files.append("parallax-layers.mp4")
    if method in ("warp", "both"):
        f = render.factor(d, float(d.max()), float(d.min())).astype(np.float32)
        rgb = rgba[..., :3]
        render.write(outdir / "parallax-warp.mp4",
                     lambda i: _weather(render.frame_warp(rgb, f, (m := render.motion(move, i / frames)), reach, w, h), sky, i, m, reach), frames, w, h, FPS, crop)
        files.append("parallax-warp.mp4")
        if figure is not None:
            say("the per-pixel warp has no figure: it moves the picture itself, not layers")
    say(f"{frames} frames per video in {time.time() - t0:.1f} s")

    # the web page: layers as WebP beside the page, scene.json for the script
    web = []
    for i, layer in enumerate(layers):
        name = f"layer-{i + 1}.webp"
        Image.fromarray(layer["rgba"], "RGBA").save(outdir / name, quality=90, method=5)
        web.append({"file": name, "factor": layer["factor"]})
    if figure is not None:   # an animated layer riding on the foreground, nearest of all
        ims = [Image.fromarray(f, "RGBA") for f in figure]
        ms = round(seconds * 1000 / (cycles * len(figure)))
        ims[0].save(outdir / "figure.webp", save_all=True, append_images=ims[1:], duration=ms, loop=0, quality=85, method=4)
        web.insert(0, {"file": "figure.webp", "factor": layers[0]["factor"], "figure": True})
    if cut != "ledge" and len(unders) > 1:
        for i, pic in sorted(unders.items()):
            Image.fromarray(pic).save(outdir / f"under-{i + 1}.png")
            files.append(f"under-{i + 1}.png")
    elif under_pic is not None:
        Image.fromarray(under_pic).save(outdir / "under.png")
        files.append("under.png")
    sky_web, sky_files = weather.web(inputs.get("weather", "none"), w, h, seconds, outdir, floor=floor)
    # the page shows the same view: layers enlarged by w / (w - 2 crop), "over" = the overhang a side
    (outdir / "scene.json").write_text(json.dumps({"width": w, "height": h, "reach": reach / w, "over": crop / (w - 2 * crop),
                                                   "motion": move, "seconds": seconds, "zoom": render.ZOOM,
                                                   "layers": web, "weather": sky_web}, indent=1))
    parts = ("parallax.html", "parallax.css", "parallax.js", "weather.js")
    for part in parts:
        shutil.copy(HERE / "web" / part, outdir / part)
    files += [*parts, "scene.json"] + [l["file"] for l in web] + sky_files

    took = round(time.time() - started, 1)
    say(f"done in {took} s")
    print(json.dumps({"files": files, "data": {
        "model": model, "model_licence": licence, "plate": plate is not None, "cut": cut, "under": under_mode, "figure": figure is not None, "motion": move, "method": method, "layers": count,
        "width": w, "height": h, "move_px": reach, "seconds_of_video": seconds, "fps": FPS, "seconds": took,
        "factors": [l["factor"] for l in layers]}}))


main()
