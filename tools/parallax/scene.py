"""A picture as a stack of depth layers ready to move: each layer's hidden
part (what nearer layers cover) painted in, so a camera move shows ground
behind the knight instead of a transparent hole.

Fill: OpenCV Telea inpainting at half size, kept to a band as wide as the
largest move around the layer's own content (specks under 0.1 % of the
picture left out, or the band climbs a silhouette), painted from everything
at that depth or farther (a band beside the sky gets sky, not rooftop grey;
first test 2026-11-16). The farthest layer is filled completely so the frame
never shows through. Edges get a 1 px feather.
"""
import cv2
import numpy as np


def _fill(rgb, known, want):
    """Paint `want` pixels of rgb from the `known` pixels (Telea, at half size)."""
    h, w = known.shape
    small = cv2.resize(rgb, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    unknown = cv2.resize((~known).astype(np.uint8) * 255, (w // 2, h // 2), interpolation=cv2.INTER_NEAREST)
    painted = cv2.inpaint(small, unknown, 6, cv2.INPAINT_TELEA)
    painted = cv2.resize(painted, (w, h), interpolation=cv2.INTER_LINEAR)
    out = rgb.copy()
    out[want] = painted[want]
    return out


def _solid(mask, min_area):
    """The mask without its specks (connected parts smaller than min_area)."""
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    keep = np.zeros(n, bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= min_area
    return keep[labels]


def build(rgba, bands, reach):
    """bands: [(mask, nearness)] nearest first (depth.bands). reach: largest move in px.
    Returns [{"rgba", "nearness", "filled"}] nearest first."""
    rgb, alpha = rgba[..., :3], rgba[..., 3] > 0
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * reach + 1, 2 * reach + 1))
    layers, nearer = [], np.zeros(alpha.shape, bool)
    for i, (mask, nearness) in enumerate(bands):
        own = mask & alpha
        if i == len(bands) - 1:   # farthest: fill everything behind
            want = ~own
        else:   # a band round its own content, where nearer layers hide it
            near_own = cv2.dilate(_solid(own, alpha.size // 1000).astype(np.uint8), kernel) > 0
            want = near_own & nearer & ~own
        behind = alpha & ~nearer   # this layer and everything farther
        painted = _fill(rgb, own if i == len(bands) - 1 else behind, want) if want.any() else rgb
        a = (own | want).astype(np.float32)
        a = cv2.GaussianBlur(a, (3, 3), 0.7) if i < len(bands) - 1 else a   # soft 1 px edge
        layer = np.dstack([painted, (a * 255).round().astype(np.uint8)])
        layers.append({"rgba": layer, "nearness": nearness, "filled": int(want.sum())})
        nearer |= own
    return layers
