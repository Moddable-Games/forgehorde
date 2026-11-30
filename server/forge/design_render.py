"""Drawing a design with Skia, the engine the editor uses in the browser (CanvasKit), so
what is seen while editing is what every export holds. js/design/draw.js is the browser's
copy of this file: change both together.

Exports from here: PNG, JPEG and WebP at any scale; PDF (vectors and text kept, effects
drawn at 300 dpi); print PDF (PDF/X-4, CMYK through Ghostscript, bleed and crop marks);
a CMYK proof (how the print colours will look) and the print check (picture resolution,
fonts that may not be embedded).
"""
import io
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import skia

from . import designs, fonts, uploads

BLEND = {"normal": skia.BlendMode.kSrcOver, "multiply": skia.BlendMode.kMultiply, "screen": skia.BlendMode.kScreen,
         "overlay": skia.BlendMode.kOverlay, "darken": skia.BlendMode.kDarken, "lighten": skia.BlendMode.kLighten,
         "color-dodge": skia.BlendMode.kColorDodge, "color-burn": skia.BlendMode.kColorBurn,
         "hard-light": skia.BlendMode.kHardLight, "soft-light": skia.BlendMode.kSoftLight,
         "difference": skia.BlendMode.kDifference, "exclusion": skia.BlendMode.kExclusion,
         "hue": skia.BlendMode.kHue, "saturation": skia.BlendMode.kSaturation, "color": skia.BlendMode.kColor,
         "luminosity": skia.BlendMode.kLuminosity}
CUBIC = skia.SamplingOptions(skia.CubicResampler.Mitchell())
MM = 72 / 25.4


# ---- colours and fills ----------------------------------------------------------------

def colour(c, alpha=1.0):
    """'#rrggbb' or '#rrggbbaa' -> skia Color, times alpha."""
    c = c.lstrip("#")
    a = int(c[6:8], 16) if len(c) == 8 else 255
    return skia.Color(int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), round(a * alpha))


def fill_paint(fill, w, h, alpha=1.0):
    """A paint for a colour or gradient fill over a w x h box, or None for no fill."""
    if fill is None:
        return None
    p = skia.Paint(AntiAlias=True)
    if isinstance(fill, str):
        p.setColor(colour(fill, alpha))
        return p
    stops = fill["stops"]
    cols = [colour(c, alpha) for _, c in stops]
    pos = [float(s) for s, _ in stops]
    if fill["type"] == "radial":
        p.setShader(skia.GradientShader.MakeRadial(skia.Point(w / 2, h / 2), max(w, h) / 2 or 1, cols, pos))
    else:
        a = math.radians(fill.get("angle", 0))
        half = (abs(w * math.cos(a)) + abs(h * math.sin(a))) / 2
        dx, dy = math.cos(a) * half, math.sin(a) * half
        p.setShader(skia.GradientShader.MakeLinear(
            [skia.Point(w / 2 - dx, h / 2 - dy), skia.Point(w / 2 + dx, h / 2 + dy)], cols, pos))
    return p


def shadow_filters(effects):
    """Each shadow or glow as its own shadow-only filter: they are drawn under the layer,
    every one from the layer itself (not from each other), as CSS box-shadow lists do."""
    out = []
    for e in effects or []:
        if e["type"] in ("shadow", "glow"):
            sigma = max(float(e.get("size", 8)), 0.0) / 2
            dx, dy = (float(e.get("x", 0)), float(e.get("y", 0))) if e["type"] == "shadow" else (0.0, 0.0)
            col = colour(e.get("colour") or ("#000000" if e["type"] == "shadow" else "#ffffff"), float(e.get("opacity", 1)))
            out.append(skia.ImageFilters.DropShadowOnly(dx, dy, sigma, sigma, col))
    return out


def blur_filter(effects):
    """The layer's blur effects as one filter on the layer itself, or None."""
    sigma = sum(max(float(e.get("size", 8)), 0.0) / 2 for e in effects or [] if e["type"] == "blur")
    return skia.ImageFilters.Blur(sigma, sigma, skia.TileMode.kDecal) if sigma else None


def effect_reach(effects):
    """How far a layer's effects reach past its box, in points."""
    return max([float(e.get("size", 8)) * 1.5 + abs(float(e.get("x", 0))) + abs(float(e.get("y", 0)))
                for e in effects or []] or [0.0])


# ---- SVG path data (skia-python has no parser; CanvasKit's MakeFromSVGString reads the same) ----

_TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_ARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def svg_path(d):
    """SVG path data -> skia.Path (every command, arcs included)."""
    path = skia.Path()
    tokens = _TOKEN.findall(d or "")
    i, cmd = 0, None
    x = y = sx = sy = 0.0
    last_ctrl = None   # (x, y, kind) of the last curve's second control point, for S and T
    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
            if cmd in "Zz":
                path.close()
                x, y, last_ctrl = sx, sy, None
                continue
        if cmd is None:
            break
        n = _ARGS[cmd.upper()]
        if i + n > len(tokens):
            break
        a = [float(t) for t in tokens[i:i + n]]
        i += n
        rel = cmd.islower()
        C = cmd.upper()
        ox, oy = (x, y) if rel else (0.0, 0.0)
        if C == "M":
            x, y = ox + a[0], oy + a[1]
            path.moveTo(x, y)
            sx, sy = x, y
            cmd = "l" if rel else "L"            # pairs after a move are lines
            last_ctrl = None
        elif C == "L":
            x, y = ox + a[0], oy + a[1]
            path.lineTo(x, y)
            last_ctrl = None
        elif C == "H":
            x = (x if rel else 0) + a[0]
            path.lineTo(x, y)
            last_ctrl = None
        elif C == "V":
            y = (y if rel else 0) + a[0]
            path.lineTo(x, y)
            last_ctrl = None
        elif C == "C":
            c1 = (ox + a[0], oy + a[1]); c2 = (ox + a[2], oy + a[3]); x, y = ox + a[4], oy + a[5]
            path.cubicTo(*c1, *c2, x, y)
            last_ctrl = (c2[0], c2[1], "c")
        elif C == "S":
            c1 = (2 * x - last_ctrl[0], 2 * y - last_ctrl[1]) if last_ctrl and last_ctrl[2] == "c" else (x, y)
            c2 = (ox + a[0], oy + a[1]); x, y = ox + a[2], oy + a[3]
            path.cubicTo(*c1, *c2, x, y)
            last_ctrl = (c2[0], c2[1], "c")
        elif C == "Q":
            c1 = (ox + a[0], oy + a[1]); x, y = ox + a[2], oy + a[3]
            path.quadTo(*c1, x, y)
            last_ctrl = (c1[0], c1[1], "q")
        elif C == "T":
            c1 = (2 * x - last_ctrl[0], 2 * y - last_ctrl[1]) if last_ctrl and last_ctrl[2] == "q" else (x, y)
            x, y = ox + a[0], oy + a[1]
            path.quadTo(*c1, x, y)
            last_ctrl = (c1[0], c1[1], "q")
        elif C == "A":
            x, y = ox + a[5], oy + a[6]
            path.arcTo(a[0], a[1], a[2], skia.Path.ArcSize.kLarge_ArcSize if a[3] else skia.Path.ArcSize.kSmall_ArcSize,
                       skia.PathDirection.kCW if a[4] else skia.PathDirection.kCCW, x, y)
            last_ctrl = None
    return path


# ---- text ---------------------------------------------------------------------------

def make_font(ps, size):
    """A skia Font with linear metrics and no hinting, so widths are the same at every
    zoom and in CanvasKit (draw.js makes its fonts the same way)."""
    try:
        face = fonts.typeface(ps or fonts.DEFAULT)
    except ValueError:            # not on this machine: drawn in the default, as the editor does
        face = fonts.typeface(fonts.DEFAULT)
    f = skia.Font(face, float(size))
    f.setLinearMetrics(True)
    f.setSubpixel(True)
    f.setHinting(skia.FontHinting.kNone)
    return f


def _advances(font, s, spacing):
    glyphs = font.textToGlyphs(s)
    widths = font.getWidths(glyphs)
    xs, x = [], 0.0
    for wdt in widths:
        xs.append(x)
        x += wdt + spacing
    return xs, (x - spacing if widths else 0.0)


def text_lines(layer, font=None):
    """The text broken into lines that fit the layer's width: [(line, [glyph x], width)],
    plus the line height. Greedy breaking at spaces, as draw.js does."""
    font = font or make_font(layer.get("font"), layer.get("size", 24))
    spacing = float(layer.get("spacing", 0))
    width = float(layer.get("w", 0))
    out = []
    for para in str(layer.get("text", "")).split("\n"):
        line = ""
        for word in para.split(" "):
            cand = f"{line} {word}" if line else word
            if line and width > 0 and _advances(font, cand, spacing)[1] > width + 0.01:
                out.append(line)
                line = word
            else:
                line = cand
        out.append(line)
    return [(s, *_advances(font, s, spacing)) for s in out], float(layer.get("size", 24)) * float(layer.get("line", 1.2))


def text_height(layer):
    lines, lh = text_lines(layer)
    return len(lines) * lh


def _draw_text(c, layer):
    font = make_font(layer.get("font"), layer.get("size", 24))
    lines, lh = text_lines(layer, font)
    m = font.getMetrics()
    w = float(layer.get("w", 0))
    paint = fill_paint(layer.get("fill", "#000000"), w, len(lines) * lh)
    sw = float(layer.get("stroke_width", 0) or 0)
    outline = None
    if layer.get("stroke") and sw > 0:   # drawn under the fill, as lettering outlines are (sound effects)
        outline = skia.Paint(AntiAlias=True, Color=colour(layer["stroke"]), Style=skia.Paint.kStroke_Style,
                             StrokeWidth=2 * sw, StrokeJoin=skia.Paint.kRound_Join)
    align = layer.get("align", "left")
    for k, (s, xs, lw) in enumerate(lines):
        if not s:
            continue
        x0 = 0.0 if align == "left" else (w - lw) / 2 if align == "centre" else w - lw
        base = k * lh + (lh - (m.fDescent - m.fAscent)) / 2 - m.fAscent
        blob = skia.TextBlob.MakeFromPosTextH(s, [x0 + x for x in xs], base, font)
        if blob:
            if outline:
                c.drawTextBlob(blob, 0, 0, outline)
            c.drawTextBlob(blob, 0, 0, paint)


# ---- pictures -------------------------------------------------------------------------

_images = {}


def picture(src):
    """A layer's src -> skia Image (cached by file and its modification time)."""
    ref = src.split(":", 1)[1] if src.startswith("upload:") else src
    path = uploads.resolve(ref)
    key = (str(path), path.stat().st_mtime)
    if key not in _images:
        if len(_images) > 64:
            _images.clear()
        _images[key] = skia.Image.MakeFromEncoded(skia.Data.MakeFromFileName(str(path)))
    return _images[key]


def image_rects(img_w, img_h, w, h, fit):
    """(source rect, destination rect) for a picture of img_w x img_h in a w x h box."""
    if fit == "cover":
        k = max(w / img_w, h / img_h)
        sw, sh = w / k, h / k
        return skia.Rect.MakeXYWH((img_w - sw) / 2, (img_h - sh) / 2, sw, sh), skia.Rect.MakeWH(w, h)
    if fit == "contain":
        k = min(w / img_w, h / img_h)
        dw, dh = img_w * k, img_h * k
        return skia.Rect.MakeWH(img_w, img_h), skia.Rect.MakeXYWH((w - dw) / 2, (h - dh) / 2, dw, dh)
    return skia.Rect.MakeWH(img_w, img_h), skia.Rect.MakeWH(w, h)


def panel_rects(img_w, img_h, w, h, zoom=1.0, focus=(0.5, 0.5)):
    """(source rect, destination rect) for a comic panel: the picture covers the w x h box,
    zoomed about the point of the picture at focus, kept inside the picture."""
    k = max(w / img_w, h / img_h) * max(1.0, float(zoom))
    sw, sh = w / k, h / k
    sx = min(max(float(focus[0]) * img_w - sw / 2, 0), img_w - sw)
    sy = min(max(float(focus[1]) * img_h - sh / 2, 0), img_h - sh)
    return skia.Rect.MakeXYWH(sx, sy, sw, sh), skia.Rect.MakeWH(w, h)


def _draw_panel(c, layer):
    """A comic panel: its fill, the picture clipped to the box, the border inside the box."""
    w, h = float(layer["w"]), float(layer["h"])
    box = skia.Rect.MakeWH(w, h)
    if layer.get("fill"):
        c.drawRect(box, skia.Paint(Color=colour(layer["fill"])))
    if layer.get("src"):
        img = picture(layer["src"])
        src, dst = panel_rects(img.width(), img.height(), w, h, layer.get("zoom", 1), layer.get("focus") or (0.5, 0.5))
        c.save()
        c.clipRect(box, skia.ClipOp.kIntersect, True)
        c.drawImageRect(img, src, dst, CUBIC, skia.Paint(AntiAlias=True), skia.Canvas.kStrict_SrcRectConstraint)
        c.restore()
    bw = float(layer.get("border_width", 4))
    if layer.get("border", "#000000") and bw > 0:
        c.drawRect(skia.Rect.MakeXYWH(bw / 2, bw / 2, w - bw, h - bw),
                   skia.Paint(AntiAlias=True, Color=colour(layer.get("border", "#000000")), Style=skia.Paint.kStroke_Style, StrokeWidth=bw))


def _draw_balloon(c, layer):
    """A comic balloon or caption (design_balloon): every piece stroked at twice the edge
    width, every piece filled on top (so only the outer edge shows, and linked parts read as
    one shape), then the words of each lobe."""
    from . import design_balloon as B
    pieces = [svg_path(d) for d in B.outline(layer)]
    ew = float(layer.get("edge_width", 1.5))
    if layer.get("edge", "#111111") and ew > 0:
        stroke = skia.Paint(AntiAlias=True, Color=colour(layer.get("edge", "#111111")), Style=skia.Paint.kStroke_Style,
                            StrokeWidth=2 * ew, StrokeJoin=skia.Paint.kRound_Join)
        if layer.get("shape") == "whisper":
            stroke.setPathEffect(skia.DashPathEffect.Make([ew * 4, ew * 3], 0))
        for pc in pieces:
            c.drawPath(pc, stroke)
    fill = fill_paint(layer.get("bg", "#ffffff"), float(layer.get("w", 0)), float(layer.get("h", 0)))
    for pc in pieces:
        c.drawPath(pc, fill)
    for t in B.all_words(layer):   # its own words, then each linked part's
        lines, lh = text_lines(t)
        c.save()
        c.translate(t["x"], t["y"] + max(0.0, (t["h"] - len(lines) * lh) / 2))
        _draw_text(c, t)
        c.restore()


def _draw_image(c, layer):
    img = picture(layer["src"])
    w, h = float(layer["w"]), float(layer["h"])
    src, dst = image_rects(img.width(), img.height(), w, h, layer.get("fit", "fill"))
    if layer.get("flip"):
        c.translate(w, 0)
        c.scale(-1, 1)
    c.drawImageRect(img, src, dst, CUBIC, skia.Paint(AntiAlias=True), skia.Canvas.kStrict_SrcRectConstraint)


# ---- shapes and traced vectors ----------------------------------------------------------

def _draw_shape(c, layer):
    w, h = float(layer["w"]), float(layer["h"])
    kind = layer.get("shape", "rect")
    fill = fill_paint(layer.get("fill"), w, h)
    stroke = None
    if layer.get("stroke") and float(layer.get("stroke_width", 0)) > 0:
        stroke = skia.Paint(AntiAlias=True, Color=colour(layer["stroke"]), Style=skia.Paint.kStroke_Style,
                            StrokeWidth=float(layer["stroke_width"]))
    if kind == "path":
        path = svg_path(layer.get("d", ""))
        vw, vh = layer.get("view") or [w, h]
        c.scale(w / (vw or 1), h / (vh or 1))
        draws = [lambda p: c.drawPath(path, p)]
    elif kind == "ellipse":
        draws = [lambda p: c.drawOval(skia.Rect.MakeWH(w, h), p)]
    elif kind == "line":
        draws = [lambda p: c.drawLine(0, 0, w, h, p)]
        fill = None
        if stroke is None:
            stroke = skia.Paint(AntiAlias=True, Color=colour(layer.get("fill") if isinstance(layer.get("fill"), str) else "#000000"),
                                Style=skia.Paint.kStroke_Style, StrokeWidth=2)
    else:
        r = min(float(layer.get("radius", 0)), w / 2, h / 2)
        draws = [lambda p: c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeWH(w, h), r, r), p)]
    for draw in draws:
        if fill:
            draw(fill)
        if stroke:
            draw(stroke)


def _draw_vector(c, layer):
    w, h = float(layer["w"]), float(layer["h"])
    vw, vh = layer.get("view") or [w, h]
    c.scale(w / (vw or 1), h / (vh or 1))
    for p in layer.get("paths") or []:
        paint = fill_paint(p.get("fill"), vw, vh)
        if paint:
            c.drawPath(svg_path(p.get("d", "")), paint)


def _draw_effect(c, layer):
    """An ISF effect: the browser draws it; exports use the picture the editor saved of it
    (the whole page with the effect applied), stretched over the layer's box (the page)."""
    if layer.get("baked"):
        _draw_image(c, {"src": layer["baked"], "w": layer.get("w", 0), "h": layer.get("h", 0), "fit": "fill"})


DRAW = {"text": _draw_text, "image": _draw_image, "shape": _draw_shape, "vector": _draw_vector, "effect": _draw_effect,
        "panel": _draw_panel, "balloon": _draw_balloon}


# ---- layers and pages -------------------------------------------------------------------

def _group_paint(layer):
    """The paint for the layer's own group (opacity, blend), or None when plain."""
    opacity = float(layer.get("opacity", 1))
    blend = layer.get("blend", "normal")
    if opacity >= 1 and blend == "normal":
        return None
    return skia.Paint(Alphaf=opacity, BlendMode=BLEND[blend])


def draw_layer(c, layer, part="all"):
    """One layer. part: "all"; "effects" (only its shadows and glows, for a print PDF's
    flattened base); "content" (all but its shadows and glows, drawn as vectors over it)."""
    if layer.get("hidden"):
        return
    effects = layer.get("effects") or []
    group = _group_paint(layer)
    if layer["type"] == "group":
        if group:
            c.saveLayer(None, group)
        blur = blur_filter(effects)
        for f in shadow_filters(effects) if part != "content" else []:
            c.saveLayer(None, skia.Paint(ImageFilter=f))
            for child in layer.get("layers") or []:
                draw_layer(c, child)
            c.restore()
        if part != "effects":
            if blur:
                c.saveLayer(None, skia.Paint(ImageFilter=blur))
            for child in layer.get("layers") or []:
                draw_layer(c, child)
            if blur:
                c.restore()
        if group:
            c.restore()
        return
    w, h = float(layer.get("w", 0)), float(layer.get("h", 0))
    reach = effect_reach(effects)
    hh = max(h, text_height(layer)) if layer["type"] == "text" else h
    pad = reach + (float(layer.get("size", 24)) if layer["type"] == "text" else 0)
    bounds = skia.Rect.MakeLTRB(-pad, -pad, w + pad, hh + pad)
    c.save()
    c.translate(float(layer.get("x", 0)) + w / 2, float(layer.get("y", 0)) + h / 2)
    c.rotate(float(layer.get("rotate", 0)))
    c.translate(-w / 2, -h / 2)
    if group:
        c.saveLayer(None, group)
    for f in shadow_filters(effects) if part != "content" else []:
        c.saveLayer(bounds, skia.Paint(ImageFilter=f))
        DRAW[layer["type"]](c, layer)
        c.restore()
    if part != "effects":
        blur = blur_filter(effects)
        if blur:
            c.saveLayer(bounds, skia.Paint(ImageFilter=blur))
        DRAW[layer["type"]](c, layer)
        if blur:
            c.restore()
    if group:
        c.restore()
    c.restore()


def draw_page(c, page, bleed=0.0):
    """The page with its trim's top left at the canvas origin; the background reaches
    `bleed` points past the trim on every side."""
    w, h = float(page["width"]), float(page["height"])
    bg = page.get("background")
    if bg:
        c.save()
        c.translate(-bleed, -bleed)
        c.drawRect(skia.Rect.MakeWH(w + 2 * bleed, h + 2 * bleed), fill_paint(bg, w + 2 * bleed, h + 2 * bleed))
        c.restore()
    for layer in page.get("layers") or []:
        draw_layer(c, layer)


# ---- print: what stays vector -------------------------------------------------------------

def _solid(fill):
    """True when a fill has no see-through colour."""
    if fill is None:
        return True
    cols = [fill] if isinstance(fill, str) else [c for _, c in fill.get("stops", [])]
    return all(len(c) == 7 or c[7:9].lower() == "ff" for c in cols)


def _plain(layer):
    """"vector" (drawn as is), "split" (its shadows and glows flattened, the rest vector)
    or None (flattened with everything under it)."""
    if float(layer.get("opacity", 1)) < 1 or layer.get("blend", "normal") != "normal":
        return None
    effects = layer.get("effects") or []
    if any(e["type"] == "blur" for e in effects):
        return None
    t = layer["type"]
    if t == "effect":   # a picture of the whole page under it
        return None
    if t == "text" and not _solid(layer.get("fill", "#000000")):
        return None
    if t == "shape" and not (_solid(layer.get("fill")) and _solid(layer.get("stroke"))):
        return None
    if t == "panel" and not (_solid(layer.get("fill")) and _solid(layer.get("border"))):
        return None
    if t == "vector" and not all(_solid(p.get("fill")) for p in layer.get("paths") or []):
        return None
    return "split" if effects else "vector"


def _bounds(layer):
    """The layer's reach on the page (its turned box plus its effects), as (l, t, r, b)."""
    w, h = float(layer.get("w", 0)), float(layer.get("h", 0))
    if layer["type"] == "text":
        h = max(h, text_height(layer))
    a = math.radians(float(layer.get("rotate", 0)))
    hw = (abs(w * math.cos(a)) + abs(h * math.sin(a))) / 2
    hh = (abs(w * math.sin(a)) + abs(h * math.cos(a))) / 2
    cx, cy = float(layer.get("x", 0)) + w / 2, float(layer.get("y", 0)) + h / 2
    r = effect_reach(layer.get("effects")) + 2
    return (cx - hw - r, cy - hh - r, cx + hw + r, cy + hh + r)


def _flat_layers(layers):
    """Plain groups opened into their children (their own settings change nothing)."""
    for layer in layers or []:
        if layer.get("hidden"):
            continue
        if layer["type"] == "group" and _group_paint(layer) is None and not layer.get("effects"):
            yield from _flat_layers(layer.get("layers"))
        else:
            yield layer


def print_plan(page):
    """[(layer, mode)] bottom to top: mode "vector", "split" or "flat". A layer stays
    vector when it is plain and nothing flattened above it overlaps it (a blend or a
    see-through layer changes what is under it, so that has to be flattened too)."""
    layers = list(_flat_layers(page.get("layers")))
    flat_above, plan = [], []
    for layer in reversed(layers):
        mode = "flat" if layer["type"] == "group" else _plain(layer)
        box = _bounds(layer)
        if mode and any(box[0] < f[2] and f[0] < box[2] and box[1] < f[3] and f[1] < box[3] for f in flat_above):
            mode = None
        if mode != "vector":
            flat_above.append(box)
        plan.append((layer, mode or "flat"))
    return list(reversed(plan))


def _draw_print_page(c, page, b, dpi=300):
    """A print page: everything that must be flattened drawn into one picture at dpi (with
    the background, so blends see what they blend with), the rest drawn over it as
    vectors and text."""
    plan = print_plan(page)
    w, h = float(page["width"]), float(page["height"])
    if all(mode == "vector" for _, mode in plan):
        draw_page(c, page, b)
        return
    k = dpi / 72
    W, H = round((w + 2 * b) * k), round((h + 2 * b) * k)
    surface = skia.Surface(W, H)
    with surface as base:
        base.clear(skia.ColorWHITE)
        base.scale(k, k)
        base.translate(b, b)
        draw_page(base, {**page, "layers": []}, b)
        for layer, mode in plan:
            if mode == "flat":
                draw_layer(base, layer)
            elif mode == "split":
                draw_layer(base, layer, "effects")
    c.drawImageRect(surface.makeImageSnapshot(), skia.Rect.MakeXYWH(-b, -b, w + 2 * b, h + 2 * b), CUBIC)
    for layer, mode in plan:
        if mode == "vector":
            draw_layer(c, layer)
        elif mode == "split":
            draw_layer(c, layer, "content")


# ---- pictures out: PNG, JPEG, WebP ------------------------------------------------------

FORMATS = {"png": skia.kPNG, "jpeg": skia.kJPEG, "webp": skia.kWEBP}
MAX_PIXELS = 120_000_000


def raster(page, scale=1.0, fmt="png", bleed=False, quality=92):
    """The page as a picture: scale 1 = one pixel per point (screen pages' own size);
    dpi / 72 for print. bleed: include the print bleed around the trim."""
    b = float(page.get("bleed", 0)) if bleed and page.get("print") else 0.0
    w, h = float(page["width"]) + 2 * b, float(page["height"]) + 2 * b
    W, H = max(1, round(w * scale)), max(1, round(h * scale))
    if W * H > MAX_PIXELS:
        raise ValueError(f"{W} x {H} pixels is too large: lower the scale or dpi")
    surface = skia.Surface(W, H)
    with surface as c:
        c.clear(skia.ColorWHITE if fmt == "jpeg" or page.get("print") else skia.ColorTRANSPARENT)
        c.scale(W / w, H / h)
        c.translate(b, b)
        c.clipRect(skia.Rect.MakeXYWH(-b, -b, w, h))
        draw_page(c, page, b)
    data = surface.makeImageSnapshot().encodeToData(FORMATS[fmt], quality)
    return bytes(data)


# ---- PDF ----------------------------------------------------------------------------------

SLUG = 20.0   # points outside the bleed for crop marks


def _marks(c, w, h, b):
    """Crop marks at the trim's corners, in the slug outside the bleed."""
    p = skia.Paint(AntiAlias=True, Color=skia.ColorBLACK, Style=skia.Paint.kStroke_Style, StrokeWidth=0.25)
    gap, far = b + 3, b + SLUG
    for x in (0, w):
        for y in (0, h):
            sx = -1 if x == 0 else 1
            sy = -1 if y == 0 else 1
            c.drawLine(x + sx * gap, y, x + sx * far, y, p)
            c.drawLine(x, y + sy * gap, x, y + sy * far, p)


def pdf(doc, page_ids=None, print_=False, marks=False, flatten=False):
    """The design's pages (all, or those named) as one PDF, colours as on screen (RGB).
    print_: print pages get their bleed (and crop marks with marks); each page's
    TrimBox and BleedBox are set so printers and Ghostscript know the finished size."""
    pages = [designs.page_of(doc, p) for p in page_ids] if page_ids else doc["pages"]
    buf = skia.DynamicMemoryWStream()
    meta = skia.PDF.Metadata()
    meta.fRasterDPI = 300
    meta.fEncodingQuality = 101          # pictures kept lossless
    meta.fTitle = doc.get("name", "")
    meta.fCreator = "ForgeHorde Design editor"
    boxes = []
    with skia.PDF.MakeDocument(buf, meta) as out:
        for page in pages:
            w, h = float(page["width"]), float(page["height"])
            b = float(page.get("bleed", 0)) if print_ and page.get("print") else 0.0
            s = SLUG if marks and print_ and page.get("print") else 0.0
            pw, ph = w + 2 * (b + s), h + 2 * (b + s)
            with out.page(pw, ph) as c:
                c.translate(s + b, s + b)
                c.save()
                c.clipRect(skia.Rect.MakeXYWH(-b, -b, w + 2 * b, h + 2 * b))
                if flatten:
                    _draw_print_page(c, page, b)
                else:
                    draw_page(c, page, b)
                c.restore()
                if s:
                    _marks(c, w, h, b)
            boxes.append((pw, ph, s + b, s, w, h))
    data = bytes(buf.detachAsData())
    if not print_:
        return data
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import RectangleObject
    reader, writer = PdfReader(io.BytesIO(data)), PdfWriter()
    for pg, (pw, ph, tb, s, w, h) in zip(reader.pages, boxes):
        # PDF y runs up from the bottom; the trim is inset tb on every side
        pg.trimbox = RectangleObject([tb, tb, tb + w, tb + h])
        pg.bleedbox = RectangleObject([s, s, pw - s, ph - s])
        writer.add_page(pg)
    writer.add_metadata({"/Title": doc.get("name", ""), "/Creator": "ForgeHorde Design editor"})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


# ---- print: CMYK through Ghostscript --------------------------------------------------------

def ghostscript():
    return shutil.which("gs") or next((p for p in ("/opt/homebrew/bin/gs", "/usr/local/bin/gs") if Path(p).exists()), None)


def cmyk_profile():
    """The CMYK profile print PDFs and proofs use: settings design.cmyk_profile (an .icc
    file, e.g. the one your printer asks for), else Ghostscript's own default_cmyk.icc."""
    from .config import SETTINGS
    own = (SETTINGS.get("design") or {}).get("cmyk_profile")
    if own and Path(own).expanduser().is_file():
        return Path(own).expanduser()
    gs = ghostscript()
    if gs:
        for base in (Path(gs).resolve().parents[1] / "share/ghostscript", Path("/opt/homebrew/share/ghostscript")):
            for p in sorted(base.glob("**/iccprofiles/default_cmyk.icc")):
                return p
    return None


def print_pdf(doc, page_ids=None, marks=True):
    """A print-ready PDF: PDF/X-4 in CMYK (text and vectors kept, transparency kept, which
    X-4 allows), lossless pictures, bleed, crop marks and trim boxes."""
    gs = ghostscript()
    if not gs:
        raise ValueError("print PDFs need Ghostscript: brew install ghostscript")
    icc = cmyk_profile()
    rgb = pdf(doc, page_ids, print_=True, marks=marks, flatten=True)
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "rgb.pdf", Path(tmp) / "cmyk.pdf"
        src.write_bytes(rgb)
        args = [gs, "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite", "-dPDFX=4",
                "-dCompatibilityLevel=1.6", "-sColorConversionStrategy=CMYK", "-sProcessColorModel=DeviceCMYK",
                "-dRenderIntent=1", "-dAutoFilterColorImages=false", "-dColorImageFilter=/FlateEncode",
                "-dDownsampleColorImages=false", "-dDownsampleGrayImages=false", "-dEmbedAllFonts=true",
                "-dSubsetFonts=true"]
        if icc:
            args.append(f"-sOutputICCProfile={icc}")
        done = subprocess.run(args + [f"-sOutputFile={out}", str(src)], capture_output=True, timeout=600)
        if done.returncode or not out.exists():
            raise ValueError(f"Ghostscript failed: {(done.stderr or done.stdout).decode(errors='replace')[-400:]}")
        return out.read_bytes()


def proof(page, scale=1.0):
    """How the page's colours will print: the page drawn, taken to CMYK with the print
    profile and back (relative colorimetric, as print_pdf). PNG bytes."""
    from PIL import Image, ImageCms
    icc = cmyk_profile()
    if not icc:
        raise ValueError("no CMYK profile: install Ghostscript or set design.cmyk_profile")
    img = Image.open(io.BytesIO(raster(page, scale, "png"))).convert("RGB")
    srgb = ImageCms.createProfile("sRGB")
    cmyk = ImageCms.getOpenProfile(str(icc))
    intent = ImageCms.Intent.RELATIVE_COLORIMETRIC
    there = ImageCms.profileToProfile(img, srgb, cmyk, renderingIntent=intent, outputMode="CMYK")
    back = ImageCms.profileToProfile(there, cmyk, srgb, renderingIntent=intent, outputMode="RGB")
    out = io.BytesIO()
    back.save(out, "PNG")
    return out.getvalue()


# ---- the print check ----------------------------------------------------------------------

def check(doc):
    """What could go wrong in each page's output, worst first per page:
    [{page, layer, level: "bad" | "warn" | "note", message}]. Pictures are measured at
    the size they are drawn: 300 dpi or more for print, at least one pixel per point
    (two for sharp screens) on screen pages."""
    out = []
    for page in doc.get("pages") or []:
        pr = bool(page.get("print"))
        for layer in designs.walk(page.get("layers")):
            if layer.get("hidden"):
                continue
            say = lambda level, msg: out.append({"page": page.get("id"), "layer": layer.get("id"),
                                                 "name": layer.get("name"), "level": level, "message": msg})
            t = layer.get("type")
            if t == "balloon":
                from . import design_balloon as B
                ok, used, room = B.fits(layer, text_lines)
                if not ok:
                    say("warn", f"the words do not fit the balloon: {used} lines, room for {room} (or a word is too wide). "
                                "Make the balloon bigger, the words smaller or fewer.")
                for i, (ok, used, room) in enumerate(B.parts_fit(layer, text_lines)):
                    if not ok:
                        say("warn", f"the words of linked part {i + 2} do not fit: {used} lines, room for {room}. "
                                    "Make that part bigger, or the words fewer.")
            if t == "panel" and not layer.get("src"):
                say("note", "an empty panel: it prints as its fill and border.")
            elif t in ("image", "panel"):
                try:
                    img = picture(layer["src"])
                except ValueError as e:
                    say("bad", f"picture missing: {e}")
                    continue
                if t == "panel":
                    src, dst = panel_rects(img.width(), img.height(), float(layer["w"]) or 1, float(layer["h"]) or 1,
                                           layer.get("zoom", 1), layer.get("focus") or (0.5, 0.5))
                else:
                    src, dst = image_rects(img.width(), img.height(), float(layer["w"]) or 1, float(layer["h"]) or 1, layer.get("fit", "fill"))
                ppp = min(src.width() / max(dst.width(), 1e-6), src.height() / max(dst.height(), 1e-6))   # pixels per point
                if pr:
                    dpi = ppp * 72
                    if dpi < 150:
                        say("bad", f"{dpi:.0f} dpi at this size: it will print soft. Make it smaller, or use Upscale for print (or Trace for flat art) in its panel.")
                    elif dpi < 300:
                        say("warn", f"{dpi:.0f} dpi at this size; print wants 300. Upscale for print in its panel fixes it.")
                elif ppp < 1:
                    say("warn", f"stretched to {1 / ppp:.1f} times its pixels: it will look soft.")
            elif t == "effect":
                if not layer.get("baked"):
                    say("bad", "this effect is drawn in the browser and has no saved picture yet, so exports leave it out. Save the design (editor, REST or MCP) or POST /api/designs/{id}/bake to make it.")
                else:
                    say("note", "this effect is in exports as the picture the editor last saved; changes made outside the editor show after the next save there.")
            elif t == "text":
                try:
                    f = fonts.find(layer.get("font") or fonts.DEFAULT)
                except ValueError:
                    say("bad", f"font {layer.get('font')!r} is not on this machine: it is drawn in {fonts.DEFAULT}.")
                    continue
                if pr and not f["embed"]:
                    say("warn", f"{f['family']}'s licence does not allow embedding it in a PDF.")
            if pr and layer.get("effects"):
                say("note", "its effects are drawn as a 300 dpi picture in the PDF; the rest stays vector.")
    return out
