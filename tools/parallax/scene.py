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


def _haze(rgb, known, want):
    """Paint `want` as soft haze from the `known` pixels: a blur that only counts known
    pixels, widened scale by scale until every pixel has some (normalised convolution).
    For the sky behind a skyline: Telea pulled the city's edge colours into long streaks
    down the hidden area (2026-11-16), haze has no edges to pull."""
    h, w = known.shape
    small = cv2.resize(rgb, (w // 4, h // 4), interpolation=cv2.INTER_AREA).astype(np.float32)
    k = cv2.resize(known.astype(np.float32), (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    out = np.zeros_like(small)
    done = np.zeros(k.shape, bool)
    for sigma in (2, 6, 16, 40, 100):
        num = cv2.GaussianBlur(small * k[..., None], (0, 0), sigma)
        den = cv2.GaussianBlur(k, (0, 0), sigma)
        ok = (den > 0.02) & ~done
        out[ok] = num[ok] / den[ok, None]
        done |= ok
    out = cv2.GaussianBlur(out, (0, 0), 3)
    big = cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR)
    res = rgb.copy()
    res[want] = np.clip(big[want], 0, 255).astype(np.uint8)
    return res


def _solid(mask, min_area):
    """The mask without its specks (connected parts smaller than min_area)."""
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    keep = np.zeros(n, bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= min_area
    return keep[labels]


def figure_cut(rgb, plate, depth_pic, depth_plate, threshold=60, nearer=0.08):
    """The removed thing: where the picture differs from its clean plate (the same picture
    with the figure taken out, e.g. by Klein), closed, holes filled, the largest part only.
    Small differences elsewhere (the model redrawing rain or lights) are left out.
    Returns a float alpha 0..1 with a soft 1 px edge."""
    from scipy import ndimage
    diff = np.abs(rgb.astype(np.int16) - plate.astype(np.int16)).sum(-1) > threshold
    # only what stands nearer than the plate there: the removed figure, not the rain and
    # ledge Klein redrew beside it (those came along as a patch round the knight, 2026-11-16)
    diff &= depth_pic > depth_plate + nearer
    diff = ndimage.binary_closing(diff, np.ones((5, 5), bool), iterations=2)
    labels, n = ndimage.label(diff)
    if not n:
        raise SystemExit("the clean plate is the same as the picture: nothing was removed")
    sizes = ndimage.sum(diff, labels, range(1, n + 1))
    mask = ndimage.binary_fill_holes(labels == int(np.argmax(sizes)) + 1)
    return cv2.GaussianBlur(mask.astype(np.float32), (3, 3), 0.7)


def onto_front(front, rgb, figure, front_own):
    """The figure joins the foreground layer, both from the original picture (the rooftop keeps
    the figure's reflection; the figure moves with what it stands on, no sliding)."""
    take = front_own | (figure > 0.5)
    out = front.copy()
    out[take, :3] = rgb[take]
    out[..., 3] = np.maximum(out[..., 3], (figure * 255).round().astype(np.uint8))
    return out


def build(rgba, bands, reach, haze_last=False, under=None):
    """bands: [(mask, nearness)] nearest first (depth.bands). reach: largest move in px.
    haze_last: fill the farthest layer (sky) with soft haze instead of Telea.
    under: a picture (RGB, the picture's size) of what the nearest layer hides, painted by
    Klein, for the second layer; or {layer index: picture} for several layers. A layer with
    one takes its hidden part from it instead of Telea.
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
        farthest = i == len(bands) - 1
        fill = _haze if farthest and haze_last else _fill
        mine = under.get(i) if isinstance(under, dict) else (under if i == 1 else None)
        if mine is not None and want.any():
            painted = rgb.copy()
            painted[want] = mine[want]
        else:
            painted = fill(rgb, own if farthest else behind, want) if want.any() else rgb
        a = (own | want).astype(np.float32)
        a = cv2.GaussianBlur(a, (3, 3), 0.7) if i < len(bands) - 1 else a   # soft 1 px edge
        layer = np.dstack([painted, (a * 255).round().astype(np.uint8)])
        layers.append({"rgba": layer, "nearness": nearness, "filled": int(want.sum())})
        nearer |= own
    return layers
