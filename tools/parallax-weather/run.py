"""Parallax weather: a finished Parallax job drawn again with weather, one MP4 per weather.
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

The Parallax job's folder (beside the chosen video) holds scene.json and its layers
(layer-N.webp, figure.webp), so nothing is estimated or painted again: each weather is
only a render (tools/parallax/saved.py, render.py, weather.py).
"""
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "parallax"))
import render    # noqa: E402
import saved     # noqa: E402
import weather   # noqa: E402

FPS = 30
# "mixes": pairings that read as one sky: a falling effect with a fog under it
MIXES = ["stormRain+rpgNightFog", "steadyRain+rpgMorningMist", "winterSnow+rpgMorningMist",
         "blizzardSnow+rpgHeavyFog", "ashfall+volcanoEmbers", "eruptionEmbers+rpgNightFog",
         "swampFireflies+rpgSwampFog", "enchantedSpores+rpgForestFog", "sandstorm+dustWind"]


def say(line):
    print(line, file=sys.stderr, flush=True)


def wanted(text):
    """The weathers asked for, in order, without repeats."""
    families = {}
    for name, p in weather.PRESETS.items():
        families.setdefault(p["effect"], []).append(name)
    out = []
    for word in [w.strip() for w in str(text or "all").split(",") if w.strip()]:
        if word == "all":
            out += list(weather.PRESETS)
        elif word == "mixes":
            out += MIXES
        elif word in families:
            out += families[word]
        else:
            weather.names(word)   # raises with the known names if one is wrong
            out.append(word)
    return list(dict.fromkeys(out))


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    started = time.time()
    scene = saved.Saved(Path(inputs["video"]).parent)
    todo = wanted(inputs.get("weather", "all"))
    if inputs.get("life", "none") == "lights":
        say(f"city lights: {scene.light_up()} neon signs and windows flicker")
    n = scene.frames(FPS)
    floor = weather.floor_of(scene.layers[0]["rgba"][..., 3])
    cy = round(scene.crop * scene.h / scene.w)
    say(f"{len(todo)} weather(s) over a {scene.seconds:g} s {scene.move} loop, {scene.w} x {scene.h}"
        + (", with its figure" if scene.figure is not None else ""))
    files, tiles = [], []
    for k, name in enumerate(todo, 1):
        t0 = time.time()
        sky = weather.make(name, scene.w, scene.h, n, scene.seconds, floor=floor)
        file = "weather-" + re.sub(r"[^A-Za-z0-9]+", "-", name.replace("+", " and ")) + ".mp4"
        render.write(outdir / file, lambda i: scene.frame(i, n, sky), n, scene.w, scene.h, FPS, scene.crop)
        files.append(file)
        still = np.clip(scene.frame(round(n * 0.3), n, sky), 0, 255).astype(np.uint8)[cy:scene.h - cy, scene.crop:scene.w - scene.crop]
        tile = Image.fromarray(still).resize((480, round(480 * still.shape[0] / still.shape[1])))
        ImageDraw.Draw(tile).text((8, 6), name, fill=(255, 235, 120))
        tiles.append(tile)
        say(f"{k}/{len(todo)} {name}: {time.time() - t0:.0f} s")
    cols = min(4, len(tiles))
    rows = -(-len(tiles) // cols)
    tw, th = tiles[0].size
    sheet = Image.new("RGB", (cols * (tw + 6) - 6, rows * (th + 6) - 6), (12, 12, 16))
    for k, t in enumerate(tiles):
        sheet.paste(t, ((k % cols) * (tw + 6), (k // cols) * (th + 6)))
    sheet.save(outdir / "weathers.jpg", quality=88)
    took = round(time.time() - started, 1)
    say(f"done in {took} s")
    print(json.dumps({"files": ["weathers.jpg"] + files, "data": {
        "weathers": todo, "seconds_of_video": scene.seconds, "motion": scene.move, "figure": scene.figure is not None, "life": inputs.get("life", "none"),
        "width": scene.w, "height": scene.h, "seconds": took}}))


main()
