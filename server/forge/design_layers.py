"""A "Picture to layers" job (tools/design-layers) as a design: the background and subject
as picture layers, each paragraph as a real text layer. The font for each paragraph is
chosen by drawing its longest line in every candidate face with Skia, at the size that
gives the same ink width, and comparing those letters with the picture's own
(text-mask.png): the face whose letters overlap best wins."""
import json

import numpy as np
import skia
from PIL import Image

from . import design_render, designs, fonts, uploads

# Families tried, when installed: common sans, serif, display and mono faces.
FAMILIES = ["Helvetica", "Helvetica Neue", "Arial", "Avenir Next", "Avenir", "Futura", "Gill Sans", "Verdana",
            "Trebuchet MS", "Inter", "Instrument Sans", "DIN Alternate", "DIN Condensed", "Impact", "Arial Black",
            "Georgia", "Times New Roman", "Baskerville", "Didot", "Palatino", "Rockwell", "American Typewriter",
            "Courier New", "Menlo", "Bebas Neue", "Montserrat", "Oswald", "Roboto", "Open Sans", "Poppins"]
TRIAL = 100.0   # the size candidates are first drawn at, to measure their ink


def _candidates():
    want = {f.lower() for f in FAMILIES}
    return [f for f in fonts.listing() if f["family"].lower() in want and not f["italic"]]


def _ink(ps, size, text):
    """Alpha (0-1) of `text` drawn in `ps` at `size`, cropped to its ink, or None."""
    font = design_render.make_font(ps, size)
    width = font.measureText(text) + size
    w, h = int(width + size), int(size * 2.2)
    if w * h > 40_000_000 or w < 2:
        return None
    surf = skia.Surface(w, h)
    c = surf.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    c.drawString(text, size * 0.5, size * 1.5, font, skia.Paint(AntiAlias=True, Color=skia.ColorBLACK))
    a = surf.makeImageSnapshot().toarray()[..., 3].astype(np.float32) / 255
    ys, xs = np.nonzero(a > 0.3)
    if not len(xs):
        return None
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _overlap(a, b):
    """Intersection over union of two ink pictures at the same scale, laid over each other
    by their centres of mass (a dropped comma or a stray speck barely moves those, where it
    would stretch a box)."""
    a, b = a > 0.4, b > 0.5
    if not a.any() or not b.any():
        return 0.0
    ca, cb = np.argwhere(a).mean(0), np.argwhere(b).mean(0)
    H, W = max(a.shape[0], b.shape[0]) * 2 + 4, max(a.shape[1], b.shape[1]) * 2 + 4
    def place(m, c):
        out = np.zeros((H, W), bool)
        oy, ox = int(round(H / 2 - c[0])), int(round(W / 2 - c[1]))
        out[oy:oy + m.shape[0], ox:ox + m.shape[1]] = m
        return out
    pa, pb = place(a, ca), place(b, cb)
    union = (pa | pb).sum()
    return float((pa & pb).sum() / union) if union else 0.0


def match_font(text, target):
    """(PostScript name, size, overlap) of the face whose `text` best covers `target` (the
    picture's letters for that line, cropped to their ink)."""
    th, tw = target.shape
    best = (fonts.DEFAULT, th * 1.4, 0.0)
    for f in _candidates():
        trial = _ink(f["ps"], TRIAL, text)
        if trial is None:
            continue
        size = TRIAL * tw / trial.shape[1]
        if not 0.6 < (trial.shape[0] * size / TRIAL) / th < 1.6:   # far too tall or flat at that width
            continue
        ink = _ink(f["ps"], size, text)
        if ink is None:
            continue
        score = _overlap(ink, target)
        if score > best[2]:
            best = (f["ps"], size, score)
    return best


def _first_line_ink(layer):
    """Where the first line's ink sits inside a text layer drawn at the origin: (left,
    top, right) in points."""
    lh = layer["size"] * layer["line"]
    w, h = int(layer["w"] + layer["size"] * 2), int(lh + layer["size"])
    surf = skia.Surface(w, h)
    c = surf.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    probe = dict(layer, x=0, y=0, rotate=0, effects=[], opacity=1, blend="normal", fill="#000000",
                 text=layer["text"].split("\n")[0])
    design_render.draw_layer(c, probe)
    a = surf.makeImageSnapshot().toarray()[..., 3]
    ys, xs = np.nonzero(a > 80)
    return (float(xs.min()), float(ys.min()), float(xs.max() + 1)) if len(xs) else (0.0, 0.0, layer["w"])


def _crop_ink(mask, box):
    """The picture's letters for one line, cropped to their ink, and that ink's box: only
    shapes whose middle is inside the line's box, so neighbouring lines stay out."""
    from scipy import ndimage
    x, y, w, h = box
    pad = h * 0.4
    H, W = mask.shape
    x0, y0, x1, y1 = max(0, int(x - pad)), max(0, int(y - pad)), min(W, int(x + w + pad)), min(H, int(y + h + pad))
    labels, n = ndimage.label(mask[y0:y1, x0:x1])
    if not n:
        return None, None
    centres = ndimage.center_of_mass(np.ones_like(labels), labels, range(1, n + 1))
    sizes = ndimage.sum(np.ones_like(labels), labels, range(1, n + 1))
    inside = [k for k, (cy, cx) in enumerate(centres) if y <= y0 + cy <= y + h and x - pad <= x0 + cx <= x + w + pad]
    total = sum(sizes[k] for k in inside)
    # specks (a few bright pixels of the picture behind) would stretch the ink box
    keep = [k + 1 for k in inside if sizes[k] >= 0.002 * total]
    m = np.isin(labels, keep)
    ys, xs = np.nonzero(m)
    if not len(xs):
        return None, None
    return m[ys.min():ys.max() + 1, xs.min():xs.max() + 1], (x0 + xs.min(), y0 + ys.min(), x0 + xs.max() + 1, y0 + ys.max() + 1)


def from_job(job, who, name=None):
    """A new design from a design-layers job: returns (saved design, notes)."""
    from .jobs import get as get_job, output_path
    if not name:   # the job's label in the Gallery, else a plain name
        params = (get_job(job) or {}).get("params", {})
        name = params.get("label") or "Picture layers"
    found = output_path(job, "layers.json")
    if not found:
        raise ValueError("it has no layers.json")
    data = json.loads(found.read_text())
    mask = np.array(Image.open(uploads.resolve(f"job:{job}/text-mask.png")).convert("L")) > 127
    W, H = data["width"], data["height"]
    layers = [{"type": "image", "name": "Background", "src": f"job:{job}/{data['background']}",
               "x": 0, "y": 0, "w": W, "h": H, "fit": "fill"}]
    if data.get("subject"):
        x0, y0, x1, y1 = data["subject"]["box"]
        layers.append({"type": "image", "name": "Subject", "src": f"job:{job}/{data['subject']['file']}",
                       "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "fit": "fill"})
    notes = []
    for p in data["text"]:
        lines = p["lines"]
        inks = [_crop_ink(mask, ln["box"]) for ln in lines]
        longest = max(range(len(lines)), key=lambda k: len(lines[k]["text"]) if inks[k][0] is not None else -1)
        target, _ = inks[longest]
        if target is None:
            continue
        ps, size, score = match_font(lines[longest]["text"], target)
        size = round(size, 1)
        tops = [ink[1][1] for ink in inks if ink[1] is not None]
        line = (tops[-1] - tops[0]) / (len(tops) - 1) / size if len(tops) > 1 else 1.2
        line = round(float(min(3.0, max(0.8, line))), 3)
        widest = max(ink[1][2] - ink[1][0] for ink in inks if ink[1] is not None)
        text = "\n".join(ln["text"] for ln in lines)
        layer = {"type": "text", "name": lines[0]["text"][:40], "text": text, "font": ps, "size": size,
                 "fill": lines[0]["colour"], "align": p["align"], "line": line, "spacing": 0,
                 "w": round(float(widest) * 1.04 + size * 0.2, 1), "h": 0, "x": 0, "y": 0}
        # put the first line's ink where the picture's was
        il, it, ir = _first_line_ink(layer)
        tx0, ty0, tx1, _ = inks[0][1] if inks[0][1] is not None else inks[longest][1]
        dx = {"left": tx0 - il, "centre": (tx0 + tx1) / 2 - (il + ir) / 2, "right": tx1 - ir}[p["align"]]
        layer["x"], layer["y"] = round(float(dx), 1), round(float(ty0 - it), 1)
        layer["h"] = round(design_render.text_height(layer), 1)
        glow = lines[0].get("glow")
        if glow:
            layer["effects"] = [{"type": "glow", "colour": glow["colour"], "size": glow["size"], "opacity": glow.get("opacity", 0.9)}]
        layers.append(layer)
        notes.append(f"{lines[0]['text'][:30]!r}: {ps} {size} pt (letters overlap {score:.0%})")
    doc = {"name": (name or "Picture layers")[:80], "pages": [{"name": "Picture", "width": W, "height": H,
           "print": False, "bleed": 0, "background": "#ffffff", "layers": layers}]}
    return designs.save(doc, who), notes
