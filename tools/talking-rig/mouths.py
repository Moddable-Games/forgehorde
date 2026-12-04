"""Mouth sheet for Catchlight's rigger: nine mouths cut from portraits of one character that share
the same framing (a neutral portrait and edits of it), laid out the way catchlight-auto-rig reads
them (crates/catchlight-auto-rig/src/mouthsheet.rs, 2026-11-30):

    1536 x 1024, 3 columns x 3 rows, read left to right, top to bottom:
    closed, closed_happy, closed_sad / half, half_happy, half_sad / wide ("ee"), round ("oh"), open ("ah")

Each mouth sits in a soft oval patch of plain skin on pure white, at one common scale and the
same place in every cell. Every mouth is cut from the same box of its portrait, so the scale and
position match because the portraits match.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SHEET_W, SHEET_H = 1536, 1024
CELL_W, CELL_H = SHEET_W // 3, SHEET_H // 3
NAMES = ["closed", "closed_happy", "closed_sad", "half", "half_happy", "half_sad", "wide", "round", "open"]


def load(path, size=None):
    im = Image.open(path).convert("RGB")
    return im.resize(size, Image.LANCZOS) if size and im.size != size else im


def box_blur(a, r):
    """Mean over a (2r+1) square, by summed-area table."""
    p = np.pad(a, r + 1, mode="edge").cumsum(0).cumsum(1)
    k = 2 * r + 1
    return (p[k:, k:] - p[:-k, k:] - p[k:, :-k] + p[:-k, :-k])[: a.shape[0], : a.shape[1]] / (k * k)


def find_mouth(neutral, opened):
    """The open mouth's box: where the open portraits differ most from the neutral one, in the
    lower middle of the face (the eyes and brows can shift a little in an edit; the mouth most)."""
    base = np.asarray(neutral, dtype=np.float32)
    diff = sum(np.abs(np.asarray(o, dtype=np.float32) - base).sum(2) for o in opened) / len(opened)
    h, w = diff.shape
    diff = box_blur(diff, max(2, w // 200))
    region = np.zeros_like(diff, dtype=bool)
    region[int(h * 0.30): int(h * 0.92), int(w * 0.25): int(w * 0.75)] = True
    diff[~region] = 0
    peak_y, peak_x = np.unravel_index(diff.argmax(), diff.shape)
    hot = diff > diff.max() * 0.35
    # keep the hot pixels near the peak (a window a quarter of the picture wide)
    win = w // 8
    ys, xs = np.nonzero(hot[max(0, peak_y - win): peak_y + win, max(0, peak_x - win): peak_x + win])
    ys, xs = ys + max(0, peak_y - win), xs + max(0, peak_x - win)
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def mouth_from_layers(layer, portrait_size):
    """The closed mouth's box in portrait pixels, from See-through's mouth layer (a square canvas
    the portrait was centred in, at the same scale when its width equals the canvas)."""
    im = Image.open(layer)
    a = np.asarray(im.convert("RGBA"))[..., 3]
    ys, xs = np.nonzero(a > 40)
    if not len(xs):
        raise ValueError("the mouth layer is empty")
    side = im.width
    scale = max(portrait_size) / side
    ox = (side - portrait_size[0] / scale) / 2
    oy = (side - portrait_size[1] / scale) / 2
    return tuple(int(round(v)) for v in ((xs.min() - ox) * scale, (ys.min() - oy) * scale,
                                         (xs.max() - ox) * scale, (ys.max() - oy) * scale))


def layer_alpha(layer, portrait_size):
    """A See-through layer's alpha in portrait pixels (0..1): the square canvas the portrait was
    centred in, cut back to the portrait and scaled to it."""
    im = Image.open(layer).convert("RGBA").getchannel("A")
    side = im.width
    scale = max(portrait_size) / side
    ox = (side - portrait_size[0] / scale) / 2
    oy = (side - portrait_size[1] / scale) / 2
    region = (ox, oy, ox + portrait_size[0] / scale, oy + portrait_size[1] / scale)
    im = im.transform(portrait_size, Image.EXTENT, region, Image.BILINEAR)
    return np.asarray(im, dtype=np.float32) / 255


# Layers drawn in front of the face: a hand on the chin, a held cup, a fringe over the lips.
# Whatever they cover round the mouth is left out of the sheet (the rig draws them over the mouth).
IN_FRONT = ["handwear", "objects", "front hair"]


def cover_from_layers(folder, portrait_size):
    """Where the layers in front of the face cover the portrait (0..1), or None if nothing does."""
    cover = None
    for name in IN_FRONT:
        path = folder / f"{name}.png"
        if path.exists():
            a = layer_alpha(path, portrait_size)
            cover = a if cover is None else np.maximum(cover, a)
    return cover


def crop_box(mouth, size):
    """One box for every cell, in the cells' 3:2 shape, round the closed mouth: wide enough for the
    widest mouth ("ee") with skin either side, and reaching down for the jaw of the open one."""
    x0, y0, x1, y1 = mouth
    mw, mh = x1 - x0, y1 - y0
    w = 2.4 * mw
    h = w / 1.5
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 + 0.12 * h
    box = [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]
    return tuple(int(round(v)) for v in box)


def skin_colour(cut):
    """The plain skin round the mouth: the median of the cut's outer ring, leaving out lines and shadow."""
    a = np.asarray(cut, dtype=np.float32)
    h, w, _ = a.shape
    yy, xx = np.mgrid[0:h, 0:w]
    r = ((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2
    ring = a[(r > 0.45) & (r < 0.8)]
    bright = ring[ring.sum(1) > np.percentile(ring.sum(1), 40)]
    return np.median(bright, axis=0)


def soft_oval(size, box, blur):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).ellipse(box, fill=255)
    return np.asarray(m.filter(ImageFilter.GaussianBlur(blur)), dtype=np.float32)[..., None] / 255


def patch(cut, skin, ovals, cover=None, cell=(CELL_W, CELL_H)):
    """One cell: the cut scaled into the cell. The drawing is kept only in a core oval round the
    mouth (skin-coloured pixels there evened out to the plain skin, so the lips' lines stay and the
    shading goes); round it a wider patch of plain skin; outside that, pure white. So the nose,
    chin, jaw and anything below the mouth never reach the sheet. cover: the cut's share hidden by
    layers in front of the face (a hand on the chin), grown a little and left as plain skin."""
    core, outer = ovals
    sx, sy = cell[0] / cut.width, cell[1] / cut.height
    scaled = lambda o: (o[0] * sx, o[1] * sy, o[2] * sx, o[3] * sy)
    a = np.asarray(cut.resize(cell, Image.LANCZOS), dtype=np.float32)
    near = np.linalg.norm(a - skin, axis=2)
    a = skin + (a - skin) * np.clip((near - 45) / 35, 0, 1)[..., None]
    keep = soft_oval(cell, scaled(core), cell[0] / 90)
    if cover is not None:
        hidden = Image.fromarray((cover * 255).astype(np.uint8)).resize(cell, Image.BILINEAR)
        hidden = hidden.filter(ImageFilter.MaxFilter(2 * (cell[0] // 64) + 1)).filter(ImageFilter.GaussianBlur(cell[0] / 120))
        keep = keep * (1 - np.asarray(hidden, dtype=np.float32)[..., None] / 255)
    plain = soft_oval(cell, scaled(outer), cell[0] / 60)
    out = 255 * (1 - plain) + plain * (skin * (1 - keep) + a * keep)
    return Image.fromarray(out.clip(0, 255).astype(np.uint8))


def ovals_for(mouth, box):
    """In the cut's pixels: the core (the lips with room for the widest and the most open mouth)
    and the plain skin patch round it, about twice the mouth's width."""
    x0, y0, x1, y1 = mouth
    mw, cx, cy = x1 - x0, (x0 + x1) / 2 - box[0], (y0 + y1) / 2 - box[1]
    core = (cx - 0.6 * mw, cy - 0.25 * mw, cx + 0.6 * mw, cy + 0.4 * mw)
    outer = (cx - mw, cy - 0.5 * mw, cx + mw, cy + 0.7 * mw)
    return core, outer


def widen(im, factor, fill):
    """`im` scaled across by `factor` about its centre, kept at its size: a narrower picture is
    padded with `fill` at the sides, a wider one cut back at them."""
    w, h = im.size
    nw = max(1, round(w * factor))
    scaled = im.resize((nw, h), Image.LANCZOS)
    if nw >= w:
        return scaled.crop(((nw - w) // 2, 0, (nw - w) // 2 + w, h))
    out = Image.new(im.mode, (w, h), fill)
    out.paste(scaled, ((w - nw) // 2, 0))
    return out


def sheet(portraits, box, mouth, out, cover=None, widths=None):
    """portraits: name -> PIL image (all the same size); cover: cover_from_layers(); widths:
    name -> factor, a mouth drawn too wide or narrow for Catchlight's reader scaled across to
    fit (the sheet measures each mouth against the closed one). Writes the sheet; returns it."""
    ovals = ovals_for(mouth, box)
    if cover is not None:   # cut from the same box as the portraits (outside the picture: uncovered)
        cover = Image.fromarray((cover * 255).astype(np.uint8)).crop(box)
    skin = skin_colour(portraits["closed"].crop(box))
    page = Image.new("RGB", (SHEET_W, SHEET_H), (255, 255, 255))
    for i, name in enumerate(NAMES):
        factor = (widths or {}).get(name, 1.0)
        crop, hidden = portraits[name].crop(box), cover
        if factor != 1.0:
            crop = widen(crop, factor, tuple(int(c) for c in skin))
            hidden = widen(cover, factor, 0) if cover is not None else None
        hidden = np.asarray(hidden, dtype=np.float32) / 255 if hidden is not None else None
        page.paste(patch(crop, skin, ovals, hidden), ((i % 3) * CELL_W, (i // 3) * CELL_H))
    page.save(out)
    return page


def check(portraits, box, mouth, out):
    """A labelled look at what was used: each portrait's face with the cut box (blue) and the found
    mouth (red)."""
    names = [n for n in NAMES if n in portraits]
    thumbs = []
    for n in names:
        im = portraits[n].copy()
        d = ImageDraw.Draw(im)
        d.rectangle(box, outline=(40, 120, 255), width=3)
        d.rectangle(mouth, outline=(255, 50, 50), width=2)
        x0, y0, x1, y1 = box
        pad = (x1 - x0) // 2
        im = im.crop((x0 - pad, y0 - pad * 2, x1 + pad, y1 + pad)).resize((300, 260))
        ImageDraw.Draw(im).text((6, 4), n, fill=(255, 255, 255))
        thumbs.append(im)
    page = Image.new("RGB", (300 * 3, 260 * 3), (30, 30, 34))
    for i, t in enumerate(thumbs):
        page.paste(t, ((i % 3) * 300, (i // 3) * 260))
    page.save(out)
