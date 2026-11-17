"""The "ground at the bottom" cut (rooftop, ledge, street, shore): three layers from the
picture's own depth, made for scenes where the nearest thing is the ground the viewer
stands on (2026-11-17, rooftop scenes B7 and C11):

- foreground: everything below the top edge of the nearest depth band (a solid roof hides
  everything under it, so no holes);
- middle: the picture, plus under the foreground either a Telea band or Klein's picture of
  the middle continuing down (`under_prompt` + `blend_under`); the foreground moves most, so
  its top edge uncovers what is under it;
- sky: the picture above a flat skyline, soft haze grown below it. The skyline is a wide
  envelope over the depth skyline (301 columns, 30 px up): a narrower one dipped between
  towers and cut a faint far tower in two, its halves moving at different speeds. A big
  red-orange moon high in the frame stays with the sky, and so do the clouds round it (the
  line drops below the moon in its columns unless a building stands in front).

Depth Anything Small finds the same roof edge and skyline as Large on the trial scenes
(within a few px), so the light model serves.
"""
import cv2
import numpy as np
from scipy import ndimage

import depth
import scene

UNDER_PROMPT = ("Fill the flat magenta area at the bottom with the scene continuing below it: "
                "what lies beyond and below the ground in the foreground, carrying on naturally down to the bottom edge, "
                "with no rooftop, ledge or floor. Keep everything that is not magenta exactly as it is: "
                "same camera, framing and lighting. No magenta left.")


def edge_of(raw):
    """The foreground's top row per column (median over 41 columns), from raw depth 0 far .. 1 near."""
    h, w = raw.shape
    near = depth.three(depth.sharpen(raw), np.full((h, w), 255, np.uint8))[0][0]
    near = ndimage.binary_fill_holes(ndimage.binary_opening(near, iterations=2))
    return ndimage.median_filter(np.where(near.any(0), near.argmax(0), h).astype(np.float32), size=41)


def magenta_under(rgb, edge, lift=6):
    """The picture with the foreground painted flat magenta (a few px above its edge, so the
    join is redrawn too): the reference for Klein's fill."""
    out = rgb.copy()
    rows = np.arange(rgb.shape[0])[:, None]
    out[rows >= edge[None, :] - lift] = (255, 0, 255)
    return out


def blend_under(rgb, below, edge):
    """Klein's picture (resized to rgb) under the edge: magenta it left painted out, colours
    matched to the picture over the 110 rows above the edge, blended in over 60 rows."""
    h = rgb.shape[0]
    rows = np.arange(h)[:, None].astype(np.float32)
    below = below.astype(np.float32)
    mag = (below[..., 0] > 180) & (below[..., 2] > 150) & (below[..., 1] < 90)
    if mag.any():
        below = cv2.inpaint(below.astype(np.uint8), ndimage.binary_dilation(mag, iterations=4).astype(np.uint8),
                            7, cv2.INPAINT_TELEA).astype(np.float32)
    pf = rgb.astype(np.float32)
    ref = (rows < edge[None, :] - 6) & (rows >= edge[None, :] - 116)
    for c in range(3):
        s, t = below[..., c][ref], pf[..., c][ref]
        below[..., c] = (below[..., c] - s.mean()) / max(float(s.std()), 1) * t.std() + t.mean()
    t = np.clip((rows - (edge[None, :] - 60)) / 60.0, 0, 1)
    t = (t * t * (3 - 2 * t))[..., None]
    return (pf * (1 - t) + np.clip(below, 0, 255) * t).astype(np.uint8), int(mag.sum())


def skyline(raw, rgb):
    """(line per column, moon mask): the flat skyline and a big moon to keep with the sky."""
    h, w = raw.shape
    top = float(np.median(raw[: h // 20]))
    hit = ndimage.binary_opening(raw > top + 0.004, np.ones((7, 3), bool))
    first = np.where(hit.any(0), hit.argmax(0), h).astype(np.float32)
    line = ndimage.gaussian_filter1d(ndimage.minimum_filter1d(first, 301), 60) - 30
    p = rgb.astype(int)
    red = (p[..., 0] > 150) & (p[..., 0] > p[..., 1] + 70)
    lab, n = ndimage.label(red)
    moon = np.zeros((h, w), bool)
    if n:
        sizes = ndimage.sum(red, lab, range(1, n + 1))
        cy = ndimage.center_of_mass(red, lab, range(1, n + 1))
        up = [i + 1 for i in range(n) if cy[i][0] < h * 0.35 and sizes[i] > h * w * 0.0015]
        if up:
            moon = ndimage.binary_fill_holes(ndimage.binary_dilation(lab == max(up, key=lambda k: sizes[k - 1]), iterations=5))
    if moon.any():
        # the moon's clouds go with the sky: in the moon's columns (and a margin either side,
        # eased in) the line drops below the moon unless a building stands in front of it. The
        # envelope, pulled up by tall buildings at the frame's edges, ran across the moon's
        # lower half, so clouds over it moved with the city and slid across its face (C11)
        ys, xs = np.where(moon)
        low = ys.max() + 10
        pad = max(40, (xs.max() - xs.min()) // 4)
        cols = np.zeros(w, np.float32)
        cols[max(0, xs.min() - pad):xs.max() + pad + 1] = 1
        cols = np.clip(ndimage.gaussian_filter1d(cols, pad / 2) * 2, 0, 1)
        wanted = ndimage.median_filter(np.where(first > low, low, first - 30).astype(np.float32), 61)   # no single-column blips
        line = line + cols * np.maximum(wanted - line, 0)
    return line, moon


def build(rgb, raw, edge, under=None):
    """Layers nearest first as scene.build returns them. under: the middle layer's picture
    with the foreground's hidden part already painted (blend_under); None = Telea band."""
    h, w = raw.shape
    rows = np.arange(h)[:, None].astype(np.float32)
    ground = rows >= edge[None, :]
    if under is None:
        band = ground & (rows < edge[None, :] + 70)
        under = cv2.inpaint(rgb, band.astype(np.uint8), 9, cv2.INPAINT_TELEA)
        filled = int(band.sum())
    else:
        filled = int(ground.sum())
    line, moon = skyline(raw, rgb)
    a = np.clip((rows - (line[None, :] - 28)) / 28.0, 0, 1)
    a = a * a * (3 - 2 * a)
    a[moon] = 0
    a = cv2.GaussianBlur(a.astype(np.float32), (0, 0), 1.5)
    known = (rows < line[None, :] - 28) | moon
    sky = scene._haze(rgb, known, ~known)
    fg_a = cv2.GaussianBlur(ground.astype(np.float32), (3, 3), 0.7)
    # fixed nearness, as in the approved B7 and C11 renders: factors 1, 0.34, 0.04
    return [
        {"rgba": np.dstack([rgb, (fg_a * 255).round().astype(np.uint8)]), "nearness": 0.8, "filled": 0},
        {"rgba": np.dstack([under, (a * 255).round().astype(np.uint8)]), "nearness": 0.25, "filled": filled},
        {"rgba": np.dstack([sky, np.full((h, w), 255, np.uint8)]), "nearness": 0.0, "filled": int((~known).sum())},
    ]
