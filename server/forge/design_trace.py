"""Picture layers traced into vector layers (VTracer, MIT): flat-colour art (logos, icons,
the cut-out subject of a flat illustration) becomes paths that stay sharp at any size, in
SVG and in print. Photos trace into thousands of shapes and are better left as pictures
(upscaled for print instead), so the result says how many shapes it made."""
import io
import re

import vtracer
from PIL import Image, ImageOps

from . import design_render, uploads

# How closely to follow the picture: more detail = more, smaller shapes.
DETAIL = {
    "low": {"filter_speckle": 10, "color_precision": 5, "layer_difference": 32},
    "medium": {"filter_speckle": 4, "color_precision": 6, "layer_difference": 16},
    "high": {"filter_speckle": 2, "color_precision": 7, "layer_difference": 8},
}
LONGEST = 1600       # pictures are traced at most this many pixels on their longest side
_TAG = re.compile(r"<path\b([^>]*)/?>")
_ATTR = re.compile(r'(\w+)="([^"]*)"')
_TOKEN = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _moved(d, dx, dy):
    """Path data with every point moved by (dx, dy). VTracer writes absolute commands
    (M, L, C, Z) under a translate(); folding that in keeps each path's `d` standalone."""
    out, axis = [], 0
    for tok in _TOKEN.findall(d):
        if tok.isalpha():
            if tok.islower() and tok not in ("z",):
                raise ValueError(f"relative path command {tok} not expected from VTracer")
            out.append(tok.upper())
            axis = 0
            continue
        v = float(tok) + (dx if axis == 0 else dy)
        axis ^= 1
        out.append(f"{v:.2f}".rstrip("0").rstrip("."))
    return " ".join(out)


def _picture(layer):
    """The part of an image layer's picture that shows, as RGBA, and where it sits in the
    layer's box: (image, (x, y, w, h) in layer points)."""
    img = Image.open(uploads.resolve(layer["src"])).convert("RGBA")
    w, h = float(layer["w"]), float(layer["h"])
    src, dst = design_render.image_rects(img.width, img.height, w, h, layer.get("fit", "fill"))
    img = img.crop((round(src.left()), round(src.top()), round(src.right()), round(src.bottom())))
    if layer.get("flip"):
        img = ImageOps.mirror(img)
    return img, (dst.left(), dst.top(), dst.width(), dst.height())


def trace(layer, detail="medium"):
    """A vector layer drawn from an image layer, in the same place; plus how many shapes."""
    if layer.get("type") != "image":
        raise ValueError("only picture layers can be traced")
    if detail not in DETAIL:
        raise ValueError(f"detail is one of {', '.join(DETAIL)}")
    img, (bx, by, bw, bh) = _picture(layer)
    k = min(1.0, LONGEST / max(img.size))
    if k < 1:
        img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
    # soft cut-out edges (half-transparent pixels) would trace as a ring of their own
    img.putalpha(img.getchannel("A").point(lambda a: 255 if a >= 128 else 0))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    config = vtracer.Config(clustering="color-cluster", hierarchical="stacked", mode="spline", corner_threshold=60,
                            length_threshold=4.0, splice_threshold=45, path_precision=2, optimize=0,
                            **DETAIL[detail])   # VTracer 1.0 (optimize 0: plain paths, as 0.6 wrote)
    svg = vtracer.convert_bytes(buf.getvalue(), config, "png")
    # the vector keeps the layer's own box (so it turns about the same centre); a picture
    # fitted inside it ("contain") is moved into place within the view instead
    w, h = float(layer["w"]), float(layer["h"])
    vw, vh = img.width * w / bw, img.height * h / bh
    ox, oy = bx * vw / w, by * vh / h
    paths = []
    for tag in _TAG.findall(svg):
        a = dict(_ATTR.findall(tag))
        if not a.get("d"):
            continue
        dx, dy = ox, oy
        if m := re.match(r"translate\(([-\d.]+)[ ,]+([-\d.]+)\)", a.get("transform", "")):
            dx, dy = dx + float(m.group(1)), dy + float(m.group(2))
        paths.append({"d": _moved(a["d"], dx, dy), "fill": a.get("fill", "#000000").lower()})
    if not paths:
        raise ValueError("nothing to trace (the picture is empty)")
    out = {key: layer[key] for key in ("rotate", "opacity", "blend", "effects", "hidden", "locked") if key in layer}
    out.update({"type": "vector", "name": f"{layer.get('name') or 'Picture'} (traced)",
                "x": layer["x"], "y": layer["y"], "w": layer["w"], "h": layer["h"],
                "view": [round(vw, 2), round(vh, 2)], "paths": paths})
    return out, len(paths)
