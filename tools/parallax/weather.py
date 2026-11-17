"""Weather drawn over a parallax scene, so source pictures can be dry and clear (Mark,
2026-11-16: rain painted into the picture moved with whichever layer it fell in).

Modelled on the weather of RPGJS / CanvasEngine (@canvasengine/presets, MIT): one effect
per preset, a shared vocabulary (speed, wind, density, colours, sway, spin, flicker, haze),
and the same preset names (lightRain, winterSnow, rpgNightFog, volcanoEmbers, ...), so a
scene and the game can use the same words. Our own code: it has to loop for video, so every
motion completes a whole number of cycles over the clip and the last frame leads into the
first.

Effects
- particles: rain (streaks along their motion), snow, ash, embers, leaves, petals,
  fireflies, spores, sand. Two sheets each, far (small, faint, slower, follows the camera
  a little) and near (bigger, brighter, follows it more than the nearest layer).
- fog: tileable noise drifting sideways, heavier towards the bottom, under `height`.

Mixes: "steadyRain+rpgNightFog" (any presets joined by +). Every effect has draw_back
(drawn just behind the nearest layer: fog) and draw_front (on top: particles).
"""
import math

import cv2
import numpy as np

# ---- particle styles -------------------------------------------------------------
# size px (near sheet; far is 0.55 x), fall: screen heights per loop (near; far 0.6 x),
# drift: screen widths per loop of sideways travel at full wind, sway px and cycles per
# loop, spin turns per loop, alpha range, flicker cycles per loop (0 = steady), blend,
# shape: streak | dot | flake (ellipse that turns) | glow
STYLES = {
    "rain":      {"shape": "streak", "colours": ["#cdd7eb"], "size": (26, 52), "fall": 9, "sway": 0, "alpha": (0.25, 0.45), "blend": "normal"},
    "snow":      {"shape": "dot", "colours": ["#ffffff", "#e8f0ff"], "size": (3.5, 7), "fall": 1.2, "sway": 14, "alpha": (0.6, 0.95), "blend": "normal"},
    "ash":       {"shape": "dot", "colours": ["#c9c3bb", "#e2ddd5", "#a29d96"], "size": (2.5, 5), "fall": 0.8, "sway": 10, "alpha": (0.55, 0.9), "blend": "normal", "haze": ("#8f8780", 0.06)},
    "embers":    {"shape": "glow", "colours": ["#ffb347", "#ff7a2f", "#ffd27a"], "size": (2.5, 5), "fall": -1.0, "sway": 18, "alpha": (0.6, 1.0), "flicker": 9, "blend": "add"},
    "leaves":    {"shape": "flake", "colours": ["#c8742c", "#a8451f", "#d9a03a", "#7d5a23"], "size": (13, 22), "fall": 1.0, "sway": 30, "spin": 3, "alpha": (0.85, 1.0), "blend": "normal"},
    "petals":    {"shape": "flake", "colours": ["#ffc7d9", "#ffb0c8", "#fff0f4"], "size": (8, 14), "fall": 0.9, "sway": 26, "spin": 4, "alpha": (0.8, 1.0), "blend": "normal"},
    "fireflies": {"shape": "glow", "colours": ["#d8ff7a", "#fff2a0"], "size": (3, 6), "fall": 0, "sway": 40, "alpha": (0.3, 1.0), "flicker": 5, "blend": "add"},
    "spores":    {"shape": "glow", "colours": ["#a8ffe0", "#c9b8ff"], "size": (2.5, 4.5), "fall": -0.4, "sway": 24, "alpha": (0.3, 0.8), "flicker": 3, "blend": "add"},
    "sand":      {"shape": "streak", "colours": ["#efd3a3", "#d8b583"], "size": (14, 30), "fall": 0.4, "sway": 4, "alpha": (0.6, 0.95), "blend": "normal", "haze": ("#c9a77a", 0.16)},
}

# ---- presets: Studio's names and settings, mapped onto ours --------------------
# density = drops on a 1344 x 768 frame at speed 1; speed scales the fall; wind 0..1
PRESETS = {
    "lightRain":    {"effect": "rain", "speed": 0.7, "wind": 0.15, "density": 300},
    "steadyRain":   {"effect": "rain", "speed": 1.0, "wind": 0.3, "density": 650},
    "stormRain":    {"effect": "rain", "speed": 1.5, "wind": 0.75, "density": 1300},
    "lightSnow":    {"effect": "snow", "speed": 0.7, "wind": 0.18, "density": 300},
    "winterSnow":   {"effect": "snow", "speed": 1.0, "wind": 0.28, "density": 450},
    "blizzardSnow": {"effect": "snow", "speed": 2.2, "wind": 0.75, "density": 1100},
    "volcanoEmbers": {"effect": "embers", "speed": 1.0, "wind": 0.2, "density": 160},
    "eruptionEmbers": {"effect": "embers", "speed": 1.8, "wind": 0.45, "density": 420},
    "ashfall":      {"effect": "ash", "speed": 1.0, "wind": 0.25, "density": 500},
    "autumnLeaves": {"effect": "leaves", "speed": 1.0, "wind": 0.3, "density": 120},
    "autumnGust":   {"effect": "leaves", "speed": 1.6, "wind": 0.8, "density": 240},
    "sakuraPetals": {"effect": "petals", "speed": 1.0, "wind": 0.25, "density": 220},
    "sakuraStorm":  {"effect": "petals", "speed": 1.7, "wind": 0.7, "density": 600},
    "summerFireflies": {"effect": "fireflies", "speed": 1.0, "wind": 0.0, "density": 90},
    "swampFireflies": {"effect": "fireflies", "speed": 0.8, "wind": 0.0, "density": 180},
    "forestSpores": {"effect": "spores", "speed": 1.0, "wind": 0.1, "density": 120},
    "enchantedSpores": {"effect": "spores", "speed": 1.3, "wind": 0.15, "density": 260},
    "dustWind":     {"effect": "sand", "speed": 1.0, "wind": 0.7, "density": 700},
    "sandstorm":    {"effect": "sand", "speed": 1.8, "wind": 1.0, "density": 900},
    # fog: density 0..1.5 (strength), height = share of the frame from the bottom it fills
    "rpgMorningMist": {"effect": "fog", "speed": 0.16, "density": 0.7, "height": 0.45, "opacity": 0.46, "colour": "#e6e8ee"},
    "rpgForestFog":   {"effect": "fog", "speed": 0.22, "density": 1.0, "height": 0.6, "opacity": 0.52, "colour": "#d6ddd8"},
    "rpgSwampFog":    {"effect": "fog", "speed": 0.14, "density": 1.2, "height": 0.5, "opacity": 0.52, "colour": "#c4cbb4"},
    "rpgNightFog":    {"effect": "fog", "speed": 0.12, "density": 1.05, "height": 0.58, "opacity": 0.56, "colour": "#a9b0c8"},
    "rpgHeavyFog":    {"effect": "fog", "speed": 0.1, "density": 1.5, "height": 0.68, "opacity": 0.62, "colour": "#c8ccd6"},
}

SHEETS = ({"share": 0.6, "scale": 0.55, "fall": 0.6, "alpha": 0.6, "camera": 0.35},
          {"share": 0.4, "scale": 1.0, "fall": 1.0, "alpha": 1.0, "camera": 1.3})


def _rgb(hexes):
    return np.array([[int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in hexes], np.float32)


def _whole(v):
    """A number of cycles per loop: whole, so the loop closes (0 stays 0)."""
    return 0 if v == 0 else int(math.copysign(max(1, round(abs(v))), v))

SLANT = {"rain": 0.6, "sand": 5.0}   # sideways per unit of fall at full wind (others 1.2)


class Particles:
    behind = False

    def draw_back(self, out, i, cam_x, cam_y):
        return out

    def draw_front(self, out, i, cam_x, cam_y):
        return self.draw(out, i, cam_x, cam_y)

    def __init__(self, preset, w, h, frames, seconds, seed=7):
        st = STYLES[preset["effect"]]
        self.style, self.w, self.h, self.frames = st, w, h, frames
        rng = np.random.default_rng(seed)
        speed, wind = preset.get("speed", 1.0), preset.get("wind", 0.0)
        self.tan = wind * SLANT.get(preset["effect"], 1.2) * (1 if preset.get("direction", 1) >= 0 else -1)
        total = preset.get("density", 300) * (w * h) / (1344 * 768)
        per6 = seconds / 6
        self.sheets = []
        for sh in SHEETS:
            n = max(1, int(total * sh["share"]))
            size = rng.uniform(*st["size"], n) * sh["scale"]
            margin = float(st["size"][1]) * 2 + st.get("sway", 0) + 20
            span = h + 2 * margin
            base = st["fall"] * speed * sh["fall"] * per6
            turns = np.full(n, _whole(base) if base else 0)
            if abs(base) >= 3:   # vary the speed a little, keep it whole
                turns = turns + rng.integers(-1, 2, n)
            side = span * abs(self.tan) * max(1, abs(int(turns.max(initial=0)) and 1))
            self.sheets.append(sh | {
                "n": n, "size": size, "margin": margin, "span": span, "turns": turns,
                "x": rng.uniform(-margin - (side if self.tan > 0 else 0), w + margin + (side if self.tan < 0 else 0), n),
                "y": rng.uniform(0, span, n),
                "colour": rng.integers(0, len(st["colours"]), n),
                "a": rng.uniform(*st["alpha"], n) * sh["alpha"],
                "sway_k": rng.integers(1, 4, n) * (1 if st.get("sway") else 0),
                "sway_k2": rng.integers(1, 3, n),
                "phase": rng.uniform(0, 2 * math.pi, (n, 3)),
                "spin": rng.choice([-1, 1], n) * _whole(st.get("spin", 0) * per6) if st.get("spin") else np.zeros(n),
                "flick": rng.integers(max(1, int(st.get("flicker", 0) * per6 * 0.6)), int(st.get("flicker", 0) * per6 * 1.4) + 2, n) if st.get("flicker") else np.zeros(n, int),
            })
        self.colours = _rgb(st["colours"])

    def draw(self, out, i, cam_x, cam_y):
        st, t = self.style, i / self.frames
        add = st["blend"] == "add"
        for s in self.sheets:
            ox, oy = cam_x * s["camera"], cam_y * s["camera"]
            ph = s["phase"]
            if st["fall"] == 0:   # hovering (fireflies): wander round a home, no wrap
                y = s["y"] - s["margin"] + oy + st["sway"] * s["scale"] * np.cos(2 * math.pi * s["sway_k2"] * t + ph[:, 1])
                head = y
            else:
                head = (s["y"] + t * s["turns"] * s["span"] + oy) % s["span"]
                y = head - s["margin"]
            sway = st.get("sway", 0) * s["scale"] * np.sin(2 * math.pi * s["sway_k"] * t + ph[:, 0])
            x = s["x"] + head * self.tan + ox + sway
            a = s["a"].copy()
            if st.get("flicker"):
                a *= 0.5 + 0.5 * np.sin(2 * math.pi * s["flick"] * t + ph[:, 2]) ** 2
            for c in range(len(self.colours)):
                pick = np.nonzero(s["colour"] == c)[0]
                if not len(pick):
                    continue
                canvas = np.zeros((self.h, self.w), np.float32)
                for k in pick:
                    self._shape(canvas, x[k], y[k], s["size"][k], a[k], s, k, t)
                if st["shape"] == "glow":
                    canvas = canvas + cv2.GaussianBlur(canvas, (0, 0), 3 * s["scale"] + 1.5) * 7
                else:
                    canvas = cv2.GaussianBlur(canvas, (0, 0), 0.6)
                al = np.clip(canvas, 0, 1)[..., None]
                col = self.colours[c]
                out = out + col * al if add else out * (1 - al) + col * al
            if st.get("haze"):
                hc, ha = st["haze"]
                out = out * (1 - ha * s["share"]) + _rgb([hc])[0] * ha * s["share"]
        return out

    def _shape(self, canvas, x, y, size, a, s, k, t):
        f = 4   # sub-pixel positions (cv2 shift=2)
        shape = self.style["shape"]
        if shape == "streak":
            ln = math.hypot(1, self.tan)
            dx, dy = self.tan / ln * size, 1 / ln * size
            cv2.line(canvas, (int((x - dx) * f), int((y - dy) * f)), (int(x * f), int(y * f)), float(a), 1, cv2.LINE_AA, shift=2)
        elif shape == "flake":
            ang = math.degrees(s["phase"][k, 2] + 2 * math.pi * s["spin"][k] * t)
            minor = max(1, size * 0.45 * abs(math.cos(math.radians(ang))) + 1)
            cv2.ellipse(canvas, (int(x * f), int(y * f)), (int(size / 2 * f), int(minor / 2 * f)), ang, 0, 360, float(a), -1, cv2.LINE_AA, shift=2)
        else:   # dot, glow
            cv2.circle(canvas, (int(x * f), int(y * f)), max(1, int(size / 2 * f)), float(a), -1, cv2.LINE_AA, shift=2)


class Fog:
    """Tileable noise sampled along a small circle (so it drifts and the loop closes at any
    speed), heavier towards the bottom of the frame."""
    behind = True   # drawn before the nearest layer

    def draw_back(self, out, i, cam_x, cam_y):
        return self.draw(out, i, cam_x, cam_y)

    def draw_front(self, out, i, cam_x, cam_y):
        return out

    def floor(self, rows):
        """Where the fog lies thickest: per column, the row where the visible ground starts
        (the nearest layer's top edge), or None for the frame's bottom. Measured from the
        frame's bottom, the thickest fog sat behind a rooftop and hardly showed (2026-11-17)."""
        h, w = self.h, self.w
        fl = np.full(w, float(h), np.float32) if rows is None else np.asarray(rows, np.float32)
        top = fl * (1 - self.p.get("height", 0.5))
        ys = np.arange(h, dtype=np.float32)[:, None]
        r = np.clip((ys - top[None, :]) / np.maximum(1e-3, (fl - top)[None, :] * 0.7), 0, 1)
        self.weight = (r * r * (3 - 2 * r))
        self.rows = fl

    def __init__(self, preset, w, h, frames, seconds, seed=7):
        rng = np.random.default_rng(seed)
        self.w, self.h, self.frames, self.p = w, h, frames, preset
        tw, th = w // 4, h // 4
        octaves = []
        for sigma, weight in ((22, 0.7), (7, 0.3)):
            # blurred as a 3 x 3 tile and the middle kept: the noise wraps (OpenCV has no wrap border for blurs)
            big = cv2.GaussianBlur(np.tile(rng.random((th, tw)).astype(np.float32), (3, 3)), (0, 0), sigma * preset.get("scale", 1.0))
            n = big[th:2 * th, tw:2 * tw]
            n = (n - n.mean()) / (n.std() + 1e-6)
            octaves.append((n, weight))
        self.noise = sum(n * wgt for n, wgt in octaves)
        self.tw, self.th = tw, th
        self.floor(None)
        self.colour = _rgb([preset.get("colour", "#c8ccd6")])[0]
        self.radius = preset.get("speed", 0.15) * tw * 1.2 * seconds / 6   # noise px travelled per loop / (2 pi)

    def draw(self, out, i, cam_x, cam_y):
        t = 2 * math.pi * i / self.frames
        gx, gy = np.meshgrid(np.arange(self.w, dtype=np.float32) / 4, np.arange(self.h, dtype=np.float32) / 4)
        layers = []
        for sign, mul in ((1, 1.0), (-1, 0.6)):
            ox = (self.radius * mul * math.cos(sign * t) - cam_x * 0.6 / 4) % self.tw
            oy = (self.radius * mul * 0.35 * math.sin(sign * t) - cam_y * 0.6 / 4) % self.th
            mx = ((gx + ox) % self.tw).astype(np.float32)
            my = ((gy + oy) % self.th).astype(np.float32)
            layers.append(cv2.remap(self.noise, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP))
        n = 0.6 * layers[0] + 0.4 * layers[1]
        dens = self.p.get("density", 1.0)
        a = np.clip(0.55 + 0.45 * n * dens, 0, 1) * self.weight * self.p.get("opacity", 0.45) * min(1.5, dens)
        a = a[..., None]
        return out * (1 - a) + self.colour * a


class Mix:
    """Several effects at once: fog behind, particles in front, each in its turn."""
    def __init__(self, parts):
        self.parts = parts
        self.behind = any(p.behind for p in parts)

    def floor(self, rows):
        for p in self.parts:
            if hasattr(p, "floor"):
                p.floor(rows)

    def draw_back(self, out, i, cam_x, cam_y):
        for p in self.parts:
            out = p.draw_back(out, i, cam_x, cam_y)
        return out

    def draw_front(self, out, i, cam_x, cam_y):
        for p in self.parts:
            out = p.draw_front(out, i, cam_x, cam_y)
        return out

    def draw(self, out, i, cam_x, cam_y):   # everything on top (the per-pixel warp has no layers)
        return self.draw_front(self.draw_back(out, i, cam_x, cam_y), i, cam_x, cam_y)


def names(name):
    """The preset names in a weather ('none', one name, or names joined by +)."""
    if not name or name == "none":
        return []
    out = [n.strip() for n in str(name).split("+") if n.strip()]
    for n in out:
        if n not in PRESETS:
            raise SystemExit(f"no weather called {n} (known: {', '.join(PRESETS)})")
    return out


def _one(name, w, h, frames, seconds, seed):
    p = PRESETS[name]
    return Fog(p, w, h, frames, seconds, seed) if p["effect"] == "fog" else Particles(p, w, h, frames, seconds, seed)


def make(name, w, h, frames, seconds, seed=7, floor=None):
    """A weather by preset name (or a + mix), or None for 'none'. floor: see Fog.floor."""
    parts = [_one(n, w, h, frames, seconds, seed + k) for k, n in enumerate(names(name))]
    sky = None if not parts else parts[0] if len(parts) == 1 else Mix(parts)
    if sky is not None and floor is not None and hasattr(sky, "floor"):
        sky.floor(floor)
    return sky


def floor_of(nearest_alpha):
    """Per column, the first row of the nearest layer (its alpha over half), smoothed; the
    frame's height where it has none. For Fog.floor."""
    from scipy import ndimage
    solid = nearest_alpha > 127
    h = solid.shape[0]
    rows = np.where(solid.any(0), solid.argmax(0), h).astype(np.float32)
    return ndimage.median_filter(rows, 41)


def web(name, w, h, seconds, outdir, seed=7, floor=None):
    """The weather for the web page (web/weather.js): each preset resolved into plain
    settings for scene.json, so the tables above stay the one source. Fog also writes its
    tileable noise as fog-<n>.png. Returns (list of settings or None, extra file names)."""
    out, files = [], []
    for k, n in enumerate(names(name)):
        cfg, extra = _web_one(n, w, h, seconds, outdir, seed + k, k, floor)
        out.append(cfg)
        files += extra
    return (out or None), files


def _web_one(name, w, h, seconds, outdir, seed, k, floor=None):
    p = PRESETS[name]
    if p["effect"] == "fog":
        f = Fog(p, w, h, 2, seconds, seed)
        f.floor(floor)
        n = f.noise
        lo, hi = float(n.min()), float(n.max())
        cv2.imwrite(str(outdir / f"fog-{k}.png"), ((n - lo) / (hi - lo) * 255).round().astype(np.uint8))
        return {"kind": "fog", "name": name, "noise": f"fog-{k}.png", "lo": lo, "hi": hi, "tile": [f.tw, f.th],
                "height": p.get("height", 0.5), "density": p.get("density", 1.0), "opacity": p.get("opacity", 0.45),
                "colour": p.get("colour", "#c8ccd6"), "radius": f.radius,
                "floor": [round(float(v) / h, 4) for v in f.rows[::4]]}, [f"fog-{k}.png"]
    st = STYLES[p["effect"]]
    return {"kind": "particles", "name": name, "seed": seed, "style": st, "speed": p.get("speed", 1.0),
            "wind": p.get("wind", 0.0), "density": p.get("density", 300) * (w * h) / (1344 * 768),
            "slant": SLANT.get(p["effect"], 1.2), "sheets": list(SHEETS)}, []
