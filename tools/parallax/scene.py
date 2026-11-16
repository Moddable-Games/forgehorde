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


def figure_cut(rgb, plate, threshold=60):
    """The removed thing: where the picture differs from its clean plate (the same picture
    with the figure taken out, e.g. by Klein), closed, holes filled, the largest part only.
    Small differences elsewhere (the model redrawing rain or lights) are left out.
    Returns a float alpha 0..1 with a soft 1 px edge."""
    from scipy import ndimage
    diff = np.abs(rgb.astype(np.int16) - plate.astype(np.int16)).sum(-1) > threshold
    diff = ndimage.binary_closing(diff, np.ones((5, 5), bool), iterations=2)
    labels, n = ndimage.label(diff)
    if not n:
        raise SystemExit("the clean plate is the same as the picture: nothing was removed")
    sizes = ndimage.sum(diff, labels, range(1, n + 1))
    mask = ndimage.binary_fill_holes(labels == int(np.argmax(sizes)) + 1)
    return cv2.GaussianBlur(mask.astype(np.float32), (3, 3), 0.7)


def with_figure(layers, rgb, alpha, plate_depth):
    """The figure as a layer of its own among layers built from the plate: it moves with the
    ground under its feet (the plate's depth along its lowest rows), so anything nearer than
    its feet still passes in front of it."""
    solid = alpha > 0.5
    rows = np.flatnonzero(solid.any(1))
    feet = solid.copy()
    feet[: max(rows[0], rows[-1] - max(2, (rows[-1] - rows[0]) // 30))] = False
    below = np.zeros_like(solid)
    below[rows[-1] + 1: rows[-1] + 6] = feet[rows[-1]][None]   # the ground just under the feet
    nearness = float(np.median(plate_depth[below])) if below.any() else float(np.median(plate_depth[feet]))
    layer = {"rgba": np.dstack([rgb, (alpha * 255).round().astype(np.uint8)]), "nearness": nearness,
             "filled": 0, "figure": True}
    at = next((k for k, l in enumerate(layers) if l["nearness"] <= nearness), len(layers))
    return layers[:at] + [layer] + layers[at:]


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
