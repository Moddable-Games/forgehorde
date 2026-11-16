"""A character picture into a clean pixel sprite: background removed, shrunk to
its true pixel size, on one limited palette. Shared by the sprite-sheet tool's
two modes (one picture animated, or a board of frames).

No model: colour keying from the border, the art's own pixel size found from
where colours change (an autocorrelation of the edge profile, the way unfake.js
finds a grid), and each new pixel given the most common palette colour of the
source pixels it covers ("dominant" sampling, which keeps neon and outlines
sharper than averaging; normalise.mjs found the same on 2026-11-16).
"""
import numpy as np
from PIL import Image
from scipy import ndimage


def key_colour(rgba):
    """The background: real transparency if the picture has it, else the border's median colour."""
    if (rgba[..., 3] < 250).mean() > 0.05:
        return None
    rgb = rgba[..., :3].astype(np.int16)
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    return np.median(border, axis=0)


def foreground(rgba, tolerance=70):
    """Mask of the character (and anything attached to it), specks and the key's rim removed."""
    key = key_colour(rgba)
    if key is None:
        mask = rgba[..., 3] > 127
    else:
        rgb = rgba[..., :3].astype(np.float32)
        dist = np.sqrt(((rgb - key) ** 2).sum(-1))
        mask = dist > tolerance
        # A cast shadow is the key's own hue, only darker (the pink blob under a figure
        # standing on magenta, Wan clips 2026-11-16): same colour direction, less light.
        unit = key / max(np.linalg.norm(key), 1)
        norm = np.linalg.norm(rgb, axis=-1)
        same_hue = (rgb @ unit) / np.maximum(norm, 1) > 0.985
        mask &= ~(same_hue & (norm < np.linalg.norm(key)) & (norm > 0.25 * np.linalg.norm(key)))
        # The rim between figure and key is a blend of both: drop rim pixels still close to the key.
        rim = mask & ~ndimage.binary_erosion(mask)
        mask &= ~(rim & (dist < tolerance * 1.6))
    mask = ndimage.binary_opening(mask)
    labels, n = ndimage.label(mask)
    if n:
        sizes = ndimage.sum(mask, labels, range(1, n + 1))
        keep = np.concatenate([[False], sizes >= max(sizes.max() * 0.02, 30)])
        mask = keep[labels]
    return mask


def crop(rgba, mask):
    ys, xs = np.nonzero(mask)
    if not len(ys):
        raise SystemExit("no character found: the whole picture matched the background colour")
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    out = rgba[y0:y1, x0:x1].copy()
    out[..., 3] = np.where(mask[y0:y1, x0:x1], 255, 0)
    return out


def pixel_size(rgba, lo=3, hi=32):
    """The art's own pixel size in source pixels, or None when there is no clear grid.
    Colour changes between neighbours, summed per column and per row, repeat every
    pixel-size steps; the strongest repeat (autocorrelation peak) in lo..hi wins."""
    rgb = rgba[..., :3].astype(np.int16)
    solid = rgba[..., 3] > 127
    found = []
    for axis in (1, 0):
        diff = np.abs(np.diff(rgb, axis=axis)).sum(-1) > 40
        both = solid[:, 1:] & solid[:, :-1] if axis == 1 else solid[1:] & solid[:-1]
        profile = (diff & both).sum(axis=1 - axis).astype(float)
        profile -= profile.mean()
        if not profile.any():
            continue
        ac = np.correlate(profile, profile, "full")[len(profile) - 1:]
        ac /= ac[0]
        lags = np.arange(lo, min(hi, len(ac) - 1) + 1)
        best = lags[np.argmax(ac[lags])]
        if ac[best] > 0.15:
            found.append(best)
    return float(np.mean(found)) if found else None


def make_palette(rgbas, colours, iters=12):
    """One palette for every frame: k-means over the distinct colours, each weighted by the
    square root of its area. Plain median cut by pixel count gave a white coat most of the
    colours and lost a teal visor and blue jeans; counting each colour once lost the coat
    (2026-11-16, Klein street medic). The square root sits between the two."""
    px = np.concatenate([r[r[..., 3] > 127][:, :3] for r in rgbas]).astype(np.int32) // 4
    keys, counts = np.unique(px[:, 0] * 4096 + px[:, 1] * 64 + px[:, 2], return_counts=True)
    cols = np.stack([keys // 4096, (keys // 64) % 64, keys % 64], 1) * 4 + 2
    weight = np.sqrt(counts)
    # start from colours spread as far apart as possible, the heaviest first
    centres = [cols[np.argmax(weight)]]
    dist = ((cols - centres[0]) ** 2).sum(1).astype(float)
    for _ in range(min(colours, len(cols)) - 1):
        i = np.argmax(dist * weight)
        centres.append(cols[i])
        dist = np.minimum(dist, ((cols - cols[i]) ** 2).sum(1))
    c = np.array(centres, float)
    for _ in range(iters):
        label = ((cols[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
        for k in range(len(c)):
            m = label == k
            if m.any():
                c[k] = (cols[m] * weight[m, None]).sum(0) / weight[m].sum()
    return np.unique(np.clip(np.round(c), 0, 255).astype(int), axis=0)


def nearest(rgb, palette):
    """Index of the nearest palette colour for every pixel."""
    flat = rgb.reshape(-1, 3).astype(np.int32)
    out = np.empty(len(flat), np.int32)
    for s in range(0, len(flat), 200_000):
        d = ((flat[s:s + 200_000, None, :] - palette[None].astype(np.int32)) ** 2).sum(-1)
        out[s:s + 200_000] = d.argmin(1)
    return out.reshape(rgb.shape[:2])


def pixelate(rgba, factor, palette):
    """Shrink by factor (source px per art px): each new pixel takes the most common palette
    colour among the solid source pixels it covers, and is solid when most of them are."""
    h, w = rgba.shape[:2]
    oh, ow = max(1, round(h / factor)), max(1, round(w / factor))
    ys = np.minimum((np.arange(h) * oh / h).astype(int), oh - 1)
    xs = np.minimum((np.arange(w) * ow / w).astype(int), ow - 1)
    cell = (ys[:, None] * ow + xs[None, :]).ravel()
    n = len(palette)
    label = np.where(rgba[..., 3] > 127, nearest(rgba[..., :3], palette), n).ravel()
    counts = np.zeros((oh * ow, n + 1), np.int32)
    np.add.at(counts, (cell, label), 1)
    colour = counts[:, :n].argmax(1)
    solid = counts[:, :n].sum(1) > counts[:, n]
    out = np.zeros((oh * ow, 4), np.uint8)
    out[:, :3] = palette[colour]
    out[:, 3] = np.where(solid, 255, 0)
    return out.reshape(oh, ow, 4)
