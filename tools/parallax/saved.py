"""A finished parallax job, loaded back from the files it wrote (scene.json, layer-N.webp,
figure.webp), so it can be rendered again without depth, Klein or keying: the
parallax-weather tool adds weather this way in seconds.

Each layer's nearness is set to its saved factor: render.factor() maps nearness to factor
linearly between the farthest and nearest, so factors 1 ... 0.04 come back unchanged."""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageSequence

import render


class Saved:
    def __init__(self, folder):
        folder = Path(folder)
        spec_p = folder / "scene.json"
        if not spec_p.exists():
            raise SystemExit("this video has no scene.json beside it: pick a video made by the Parallax tool")
        self.spec = s = json.loads(spec_p.read_text())
        self.w, self.h, self.seconds, self.move = s["width"], s["height"], float(s["seconds"]), s["motion"]
        self.reach = max(4, round(s["reach"] * self.w))
        self.layers, self.figure, self.cycles = [], None, 1
        for entry in s["layers"]:
            im = Image.open(folder / entry["file"])
            if entry.get("figure"):
                frames = [np.array(f.convert("RGBA")) for f in ImageSequence.Iterator(im)]
                ms = im.info.get("duration", 1000 / 16) or 1000 / 16
                self.figure = frames
                self.cycles = max(1, round(self.seconds * 1000 / (ms * len(frames))))
            else:
                self.layers.append({"rgba": np.array(im.convert("RGBA")), "nearness": float(entry["factor"])})
        self.crop = render.crop_for(self.move, self.reach, self.w, self.h)
        self._fronts = {}

    def frames(self, fps=30):
        return round(self.seconds * fps)

    def at(self, i, count):
        """The layers at video frame i of count, the figure drawn onto the nearest."""
        if self.figure is None:
            return self.layers
        j = int(i / count * self.cycles * len(self.figure)) % len(self.figure)
        if j not in self._fronts:
            f = self.figure[j].astype(np.float32)
            g = self.layers[0]["rgba"].astype(np.float32)
            a = f[..., 3:4] / 255
            rgb = f[..., :3] * a + g[..., :3] * (1 - a)
            self._fronts[j] = np.dstack([rgb, np.maximum(g[..., 3], f[..., 3])]).round().astype(np.uint8)
        return [{**self.layers[0], "rgba": self._fronts[j]}] + self.layers[1:]

    def frame(self, i, count, sky=None):
        return render.frame_layers(self.at(i, count), render.motion(self.move, i / count), self.reach, self.w, self.h, sky, i)
