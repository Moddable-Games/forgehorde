"""City life on a parallax layer, from its own pixels (no model): neon signs flicker,
each on its own rhythm, every rhythm a whole number of cycles
per loop so the video still loops without a seam. After rpgjs tools/art/building-fx.py.

  lights = find(rgba)            # the lit pieces of a layer
  frame = animate(rgba, lights, phase)   # the layer at loop phase 0..1

Neon: bright, saturated pieces (signs, tubes). Most only breathe a little; about one in
five has a fault (stutter, buzz, dying) and dips hard now and then. Only whole, small
signs are used; windows and anything that runs into lit surroundings are left alone. A light dims to about a quarter (dark glass), so a dark sign keeps its shape.
"""
import math

import numpy as np
from scipy import ndimage

KINDS = ("breathe", "breathe", "breathe", "breathe", "stutter", "buzz", "dying")


def find(rgba, seed=7, max_signs=80, region=None, small=(30, 2500)):
    """The neon signs of a layer that can flicker: whole signs only, small ones first
    (Mark, 2026-11-17: whole signs, never windows or parts of a sign; many small ones
    rather than the big ones). region: an optional bool mask (h, w) of where they may be
    (the part of the layer viewers see). Returns a list of dicts: mask (soft, float32,
    cropped), box (y0, y1, x0, x1), kind, cycles, phase, speed.

    A sign is a patch clearly brighter than the wall round it (the local median over
    41 px), holes filled so its pale letters come too, mostly coloured light, not warm
    (windows are warm white or amber), and with dark wall just outside its glow: if the
    surroundings are about as bright, it is part of something bigger and is left alone."""
    import cv2
    rgb8 = rgba[..., :3]
    rgb = rgb8.astype(np.float32) / 255
    alpha = rgba[..., 3] > 200
    mx = rgb.max(-1)
    sat = (mx - rgb.min(-1)) / np.maximum(mx, 1e-3)
    hue = cv2.cvtColor(rgb8.copy(), cv2.COLOR_RGB2HSV_FULL)[..., 0].astype(np.float32) * 360 / 256
    ok = alpha if region is None else alpha & region
    wall = ndimage.median_filter(mx, 41)
    bright = ok & (mx > 0.5) & (mx > wall + 0.18)
    # pieces a few px apart are one sign (a tall sign's letters, its cap and its foot)
    lab, n = ndimage.label(ndimage.binary_dilation(bright, iterations=3))
    lab = lab * bright
    if n == 0:
        return []
    sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
    slices = ndimage.find_objects(lab)
    rng = np.random.default_rng(seed)
    out = []
    for k in [k + 1 for k in np.argsort(sizes) if small[0] <= sizes[k] <= small[1]]:   # smallest first
        if len(out) >= max_signs:
            break
        sy, sx = slices[k - 1]
        pad = 10   # the glow round a tube, and the wall past it
        y0, y1 = max(0, sy.start - pad), min(lab.shape[0], sy.stop + pad)
        x0, x1 = max(0, sx.start - pad), min(lab.shape[1], sx.stop + pad)
        core = ndimage.binary_closing(lab[y0:y1, x0:x1] == k, iterations=3)
        core = ndimage.binary_fill_holes(core) & ok[y0:y1, x0:x1]
        ring = ndimage.binary_dilation(core, iterations=7) & ~ndimage.binary_dilation(core, iterations=4)
        if not ring.any() or not ok[y0:y1, x0:x1][ring].all():
            continue
        v, s_, h_ = mx[y0:y1, x0:x1], sat[y0:y1, x0:x1], hue[y0:y1, x0:x1]
        if np.percentile(v[ring], 75) > 0.6 * np.median(v[core]):   # lit round it: part of more
            continue
        if bright[y0:y1, x0:x1][ring].mean() > 0.04:   # another lit piece touches it: a part of a sign
            continue
        if bright[y0:y1, x0:x1][core].mean() < 0.75:   # a grid of lit windows, not one sign
            continue
        if np.percentile(v[core], 90) < 0.85:   # neon glares; lit windows and screens are dimmer
            continue
        coloured = s_[core] > 0.35
        if coloured.mean() < 0.4:
            continue
        hm = np.median(h_[core][coloured])
        if 15 <= hm <= 65:   # warm: windows, lamps
            continue
        soft = np.clip(ndimage.gaussian_filter(core.astype(np.float32), 2.5) * 2.2, 0, 1)
        soft = np.maximum(soft, core) * alpha[y0:y1, x0:x1]
        out.append({"mask": soft, "box": (y0, y1, x0, x1), "kind": KINDS[rng.integers(len(KINDS))], "type": "neon",
                    "cycles": int(rng.integers(1, 4)), "phase": float(rng.random()),
                    "speed": int(rng.choice([7, 11, 13, 17, 19, 23]))})
    return out


def level(light, p):
    """How lit a light is (0 = off, 1 = as drawn) at loop phase p."""
    kind, c, ph, sp = light["kind"], light["cycles"], light["phase"], light["speed"]
    t = (p + ph) % 1
    if kind == "breathe":   # a slow, small swell
        return 0.88 + 0.12 * math.cos(2 * math.pi * c * t)
    if kind == "steady":
        return 1.0
    if kind == "off":       # a window switched off for a stretch of the loop
        return 0.12 if (t * c) % 1 < 0.35 else 1.0
    # faults: a short burst once (or c times) a loop, fast within the burst
    burst = (t * c) % 1
    if burst > 0.16:
        return 1.0
    u = burst / 0.16
    fast = 0.5 + 0.5 * math.cos(2 * math.pi * sp * u)
    if kind == "stutter":
        return 0.15 if fast > 0.5 else 1.0
    if kind == "buzz":
        return 0.55 + 0.45 * fast
    return max(0.05, 1 - 0.95 * math.sin(math.pi * u)) if fast > 0.3 else 0.1   # dying


def animate(rgba, lights, p, unlit=None):
    """The layer at loop phase p. unlit: the picture with every light off (made once by
    unlit_of), or None to make it here."""
    if unlit is None:
        unlit = unlit_of(rgba, lights)
    out = rgba.astype(np.float32)
    for L in lights:
        v = level(L, p)
        if v >= 0.999:
            continue
        y0, y1, x0, x1 = L["box"]
        m = (L["mask"] * (1 - v))[..., None]
        out[y0:y1, x0:x1, :3] = out[y0:y1, x0:x1, :3] * (1 - m) + unlit[y0:y1, x0:x1] * m
    return out.round().astype(np.uint8)


def unlit_of(rgba, lights):
    """The picture with its lights off: an unlit tube is dark glass, so its pixels drop to
    about a quarter, keeping the letters' shapes faintly (the glow round it, at the soft
    edge of each mask, fades with it)."""
    return rgba[..., :3].astype(np.float32) * 0.24
