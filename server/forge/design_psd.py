"""Photoshop files both ways, through psd-tools (MIT), the way the Audio editor goes both
ways with LMMS.

Out: one PSD layer per design layer (groups stay groups), each drawn on its own at the
export size with its effects; opacity, blend mode, name and visibility stay settings
Photoshop can change. psd-tools cannot write editable type layers, so text arrives as
pictures named by their words: for editable text use the PDF or SVG.

In: pixel, shape, smart object and fill layers become picture layers (drawn with their
masks and effects); type layers become text layers when their font is on this machine
(font, size, colour, tracking, alignment, leading from the first run), else pictures;
groups stay groups. Adjustment layers cannot be carried over and are listed as warnings,
as are clipping masks.
"""
import io
import math

import skia

from . import design_render as R
from . import designs, fonts, uploads

PSD_BLEND = {"normal": "NORMAL", "multiply": "MULTIPLY", "screen": "SCREEN", "overlay": "OVERLAY", "darken": "DARKEN",
             "lighten": "LIGHTEN", "color-dodge": "COLOR_DODGE", "color-burn": "COLOR_BURN", "hard-light": "HARD_LIGHT",
             "soft-light": "SOFT_LIGHT", "difference": "DIFFERENCE", "exclusion": "EXCLUSION", "hue": "HUE",
             "saturation": "SATURATION", "color": "COLOR", "luminosity": "LUMINOSITY"}
FROM_PSD = {v: k for k, v in PSD_BLEND.items()} | {"PASS_THROUGH": "normal", "LINEAR_DODGE": "screen",
                                                   "LINEAR_BURN": "multiply", "DISSOLVE": "normal"}


# ---- out ----------------------------------------------------------------------------------

def _pixels(layer, k, b, W, H):
    """The layer drawn alone (its own opacity and blend left to Photoshop) at k pixels per
    point: (PIL image, left, top), cut to the canvas; None when nothing shows."""
    from PIL import Image
    plain = {**layer, "opacity": 1, "blend": "normal"}
    l, t, r, bt = R._bounds(plain) if layer["type"] != "group" else (-b, -b, W / k, H / k)
    L, T = max(0, math.floor((l + b) * k)), max(0, math.floor((t + b) * k))
    Rr, B = min(W, math.ceil((r + b) * k)), min(H, math.ceil((bt + b) * k))
    if Rr <= L or B <= T:
        return None
    surface = skia.Surface(Rr - L, B - T)
    with surface as c:
        c.clear(skia.ColorTRANSPARENT)
        c.translate(-L, -T)
        c.scale(k, k)
        c.translate(b, b)
        R.draw_layer(c, plain)
    img = surface.makeImageSnapshot().toarray(colorType=skia.ColorType.kRGBA_8888_ColorType)
    return Image.fromarray(img, "RGBA"), L, T


def psd(doc, page_id=None, dpi=None):
    """One page as PSD bytes. Screen pages at their own pixels (or dpi / 72 times); print
    pages at 300 dpi (or dpi) with the bleed. Returns (bytes, notes)."""
    from PIL import Image
    from psd_tools import PSDImage
    from psd_tools.constants import BlendMode
    page = designs.page_of(doc, page_id)
    pr = bool(page.get("print"))
    k = (dpi or (300 if pr else 72)) / 72
    b = float(page.get("bleed", 0)) if pr else 0.0
    W, H = round((float(page["width"]) + 2 * b) * k), round((float(page["height"]) + 2 * b) * k)
    if W * H > R.MAX_PIXELS:
        raise ValueError(f"{W} x {H} pixels is too large for a PSD: lower the dpi")
    out = PSDImage.new("RGB", (W, H))
    notes = []
    if page.get("background"):
        bg = skia.Surface(W, H)
        with bg as c:
            c.scale(k, k)
            c.translate(b, b)
            R.draw_page(c, {**page, "layers": []}, b)
        out.create_pixel_layer(Image.fromarray(bg.makeImageSnapshot().toarray(colorType=skia.ColorType.kRGBA_8888_ColorType), "RGBA"),
                               name="Background")

    def add(layers):
        made = []
        for layer in layers or []:
            name = layer.get("name") or layer["type"]
            blend = getattr(BlendMode, PSD_BLEND[layer.get("blend", "normal")])
            opacity = round(float(layer.get("opacity", 1)) * 255)
            if layer["type"] == "group" and not layer.get("effects"):
                kids = add(layer.get("layers"))
                if kids:
                    g = out.create_group(kids, name=name, opacity=opacity,
                                         blend_mode=BlendMode.PASS_THROUGH if blend == BlendMode.NORMAL else blend)
                    g.visible = not layer.get("hidden")
                    made.append(g)
                continue
            got = _pixels({**layer, "hidden": False}, k, b, W, H)
            if not got:
                continue
            if layer["type"] == "text":
                name = f"{name}: {layer.get('text', '')[:60]}" if name == "text" or name == layer.get("text") else name
                notes.append(f"{name}: text as a picture (Photoshop type layers cannot be written)")
            img, left, top = got
            px = out.create_pixel_layer(img, name=name[:250], top=top, left=left, opacity=opacity, blend_mode=blend)
            px.visible = not layer.get("hidden")
            made.append(px)
        return made

    add(page.get("layers"))
    buf = io.BytesIO()
    out.save(buf)
    return buf.getvalue(), notes


# ---- in -----------------------------------------------------------------------------------

def _hex(rgba):
    r, g, b, a = (max(0, min(255, round(v))) for v in rgba)
    return f"#{r:02x}{g:02x}{b:02x}" + ("" if a >= 255 else f"{a:02x}")


def _text_layer(layer, base, k):
    """A Photoshop type layer as a text layer, or None when its font is not here."""
    ts = layer.typesetting
    runs = list(ts.runs)
    if not runs:
        return None
    st = runs[0].style
    ps = st.font_name
    if ps not in fonts.all_fonts():
        return None
    xx, xy, yx, yy = layer.transform[:4]
    scale = math.hypot(xx, xy) or 1
    size = float(st.font_size or 12) * scale
    fill = "#000000"
    col = st.fill_color
    if col is not None:
        vals = list(getattr(col, "values", col))
        if len(vals) == 4:          # Photoshop stores [alpha, red, green, blue], 0-1
            a, r, g, bl = vals
            fill = _hex((r * 255, g * 255, bl * 255, a * 255))
    para = ts.default_paragraph_style if not list(ts.paragraphs) else list(ts.paragraphs)[0].style
    just = getattr(para, "justification", 0) or 0
    line = 1.2 if st.auto_leading or not st.leading else float(st.leading) * scale / size
    text = ts.text.replace("\r", "\n").rstrip("\n")
    align = {1: "right", 2: "centre"}.get(int(just), "left")
    out = base | {"type": "text", "text": text, "font": ps, "size": size / k, "fill": fill, "align": align,
                  "spacing": float(st.tracking or 0) / 1000 * size / k, "line": max(0.5, min(5, line))}
    l, t, r, b = layer.bbox
    font = R.make_font(ps, out["size"])
    lines, lh = R.text_lines(out | {"w": 0}, font)
    widest = max((lw for _, _, lw in lines), default=0)
    m = font.getMetrics()
    first_base = (lh - (m.fDescent - m.fAscent)) / 2 - m.fAscent      # where draw_layer puts line one's baseline
    tx, ty = layer.transform[4] / k, layer.transform[5] / k
    if layer.text_type and "paragraph" in str(layer.text_type).lower():
        x, w = l / k, max((r - l) / k, widest)
    else:                                   # point text: the origin is the baseline's start, centre or end
        w = widest + out["size"] * 0.1
        x = tx - (w / 2 if align == "centre" else w if align == "right" else 0)
    return out | {"x": x, "y": ty - first_base, "w": w, "h": len(lines) * lh}


def import_psd(data, name=""):
    """PSD bytes -> (design, warnings). The page is the canvas: at 150 dpi or more it is a
    print page measured in points, else a screen page with one point per pixel."""
    from psd_tools import PSDImage
    from psd_tools.constants import Resource
    psd = PSDImage.open(io.BytesIO(data))
    dpi = 72.0
    try:
        res = psd.image_resources.get_data(Resource.RESOLUTION_INFO)
        dpi = float(getattr(res, "horizontal", 72)) or 72.0
        dpi = dpi / 65536 if dpi > 10000 else dpi        # stored as 16.16 fixed point
    except Exception:
        pass
    pr = dpi >= 150
    k = dpi / 72 if pr else 1.0
    warnings = []

    def picture_of(layer):
        """The layer drawn alone (masks and effects included) over the whole canvas, cut
        to what shows: (src, left, top, width, height) in pixels, or None."""
        opacity = layer.opacity
        try:
            layer.opacity = 255          # the editor applies the layer's opacity itself
            img = layer.composite(viewport=(0, 0, psd.width, psd.height))
        except Exception as e:       # an effect psd-tools cannot draw: the bare pixels, placed
            warnings.append(f"{layer.name}: drawn without its effects ({str(e).splitlines()[0]})")
            from PIL import Image
            raw = layer.topil()
            if raw is None:
                return None
            img = Image.new("RGBA", (psd.width, psd.height))
            img.paste(raw.convert("RGBA"), (layer.left, layer.top))
        finally:
            layer.opacity = opacity
        box = img.getbbox() if img is not None else None
        if not box:
            return None
        buf = io.BytesIO()
        img.convert("RGBA").crop(box).save(buf, "PNG")
        return "upload:" + uploads.save(buf.getvalue())["id"], box[0], box[1], box[2] - box[0], box[3] - box[1]

    def convert(layers):
        out = []
        for layer in layers:
            base = {"name": layer.name, "hidden": not layer.visible, "opacity": round(layer.opacity / 255, 3),
                    "blend": FROM_PSD.get(layer.blend_mode.name, "normal")}
            if layer.blend_mode.name not in FROM_PSD:
                warnings.append(f"{layer.name}: blend mode {layer.blend_mode.name} drawn as normal")
            if layer.kind == "group":
                out.append(base | {"type": "group", "layers": convert(layer)})
                continue
            if layer.kind not in ("pixel", "type", "shape", "smartobject", "solidcolorfill", "gradientfill", "patternfill"):
                warnings.append(f"{layer.name}: {layer.kind} layers cannot be carried over (left out)")
                continue
            if layer.clipping_layer if hasattr(layer, "clipping_layer") else False:
                warnings.append(f"{layer.name}: clipping mask not kept (drawn unclipped)")
            if layer.kind == "type":
                try:
                    t = _text_layer(layer, base, k)
                except Exception as e:     # unusual engine data: keep its pixels
                    t = None
                    warnings.append(f"{layer.name}: text could not be read ({e}); kept as a picture")
                if t:
                    if layer.has_effects():
                        warnings.append(f"{layer.name}: Photoshop layer effects on text are not carried over")
                    out.append(t)
                    continue
                fonts_used = ", ".join(layer.font_names or [])
                warnings.append(f"{layer.name}: font {fonts_used} is not on this machine; the text is kept as a picture")
            got = picture_of(layer)
            if not got:
                continue
            src, l, t, pw, ph = got
            # opacity and blend are drawn by the editor, so the picture is made without them
            out.append(base | {"type": "image", "src": src, "fit": "fill", "x": l / k, "y": t / k, "w": pw / k, "h": ph / k})
        return out

    layers = convert(psd)
    # Photoshop saves its own picture of the file: when ours differs (an effect psd-tools
    # cannot draw), keep that picture as a hidden, locked layer to compare against
    try:
        import numpy as np
        saved = psd.composite() if psd.has_preview() else None
        if saved is not None:
            ours = psd.composite(force=True)
            a = np.asarray(saved.convert("RGBA"), dtype=np.int16)
            b = np.asarray(ours.convert("RGBA"), dtype=np.int16)
            if a.shape == b.shape and np.abs(a - b).mean() > 2:
                buf = io.BytesIO()
                saved.convert("RGBA").save(buf, "PNG")
                layers.append({"type": "image", "name": "Photoshop's own picture (for comparison)", "hidden": True,
                               "locked": True, "src": "upload:" + uploads.save(buf.getvalue())["id"], "fit": "fill",
                               "x": 0, "y": 0, "w": psd.width / k, "h": psd.height / k})
                warnings.append("some Photoshop effects are drawn differently: Photoshop's own picture is the hidden "
                                "top layer, to compare")
    except Exception:
        pass
    page = {"name": "Page 1", "width": psd.width / k, "height": psd.height / k, "print": pr,
            "bleed": 0, "background": None, "layers": layers}
    if psd.color_mode.name not in ("RGB",):
        warnings.append(f"the file is {psd.color_mode.name}: colours are shown as RGB")
    return {"name": name or "Photoshop file", "pages": [page]}, warnings
