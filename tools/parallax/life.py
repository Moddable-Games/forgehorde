"""City life on a parallax layer, from its own pixels (no model): neon signs flicker and
lit windows go off and on, each on its own rhythm, every rhythm a whole number of cycles
per loop so the video still loops without a seam. After rpgjs tools/art/building-fx.py.

  lights = find(rgba)            # the lit pieces of a layer
  frame = animate(rgba, lights, phase)   # the layer at loop phase 0..1

Neon: bright, saturated pieces (signs, tubes). Most only breathe a little; about one in
five has a fault (stutter, buzz, dying) and dips hard now and then. Windows: small, warm,
bright pieces; a few switch off for part of the loop. A light dims to about a quarter (dark glass), so a dark sign keeps its shape.
"""
import math

import numpy as np
from scipy import ndimage

KINDS = ("breathe", "breathe", "breathe", "breathe", "stutter", "buzz", "dying")


def find(rgba, seed=7, max_neon=60, max_windows=40, region=None):
    """The lit pieces of a layer. region: an optional bool mask (h, w) of where they may
    be (the part of the layer viewers see). Returns a list of dicts: mask (soft, float32,
    cropped), box (y0, y1, x0, x1), kind, cycles, phase."""
    rgb = rgba[..., :3].astype(np.float32) / 255
    alpha = rgba[..., 3] > 200
    mx, mn = rgb.max(-1), rgb.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1e-3)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    ok = alpha if region is None else alpha & region
    seed_ = ok & (mx > 0.78) & (sat > 0.45)
    # a sign's white-hot centre and its letters are bright but pale: grow the saturated
    # tubes into the bright pixels touching them (within a few px)
    neon = ndimage.binary_propagation(seed_, mask=ok & (mx > 0.55) & ndimage.binary_dilation(seed_, iterations=5))
    warm = ok & (mx > 0.7) & (r > b * 1.25) & (g > b) & (sat > 0.25) & ~neon
    rng = np.random.default_rng(seed)
    out = []
    for mask, kind_of, limit, (lo, hi) in ((neon, "neon", max_neon, (12, 6000)), (warm, "window", max_windows, (6, 400))):
        lab, n = ndimage.label(ndimage.binary_closing(mask, iterations=2))
        if n == 0:
            continue
        sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
        keep = [k + 1 for k in np.argsort(-sizes) if lo <= sizes[k] <= hi][:limit]
        slices = ndimage.find_objects(lab)
        for k in keep:
            sy, sx = slices[k - 1]
            pad = 6 if kind_of == "neon" else 2   # the glow round a tube
            y0, y1 = max(0, sy.start - pad), min(lab.shape[0], sy.stop + pad)
            x0, x1 = max(0, sx.start - pad), min(lab.shape[1], sx.stop + pad)
            core = (lab[y0:y1, x0:x1] == k).astype(np.float32)
            soft = np.clip(ndimage.gaussian_filter(core, pad / 2.5) * 2.2, 0, 1)
            soft = np.maximum(soft, core) * alpha[y0:y1, x0:x1]
            if kind_of == "neon":
                kind = KINDS[rng.integers(len(KINDS))]
            else:
                kind = "off" if rng.random() < 0.5 else "steady"
            out.append({"mask": soft, "box": (y0, y1, x0, x1), "kind": kind, "type": kind_of,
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
