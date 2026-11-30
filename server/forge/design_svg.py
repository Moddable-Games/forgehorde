"""A design's page as SVG, written from the document (not from a drawing), so it opens as
editable text, shapes and pictures in Inkscape, Illustrator, Affinity and browsers.

Lines break where the editor breaks them (design_render.text_lines), each a <tspan> with
kerning off, as Skia draws. Fonts are embedded (subset to the letters used) for browsers;
desktop programs use the font of the same name when it is installed. Blend modes become
CSS mix-blend-mode and effects SVG filters: browsers draw both, desktop programs may not,
so the export returns notes naming those layers.
"""
import base64
import html
import io
import math

from . import design_render as R
from . import designs, fonts, uploads

import logging
logging.getLogger("fontTools").setLevel(logging.ERROR)


def _q(s):
    return html.escape(str(s), quote=True)


def _paint(fill, w, h, defs, attr="fill"):
    """An SVG fill attribute (with -opacity) for a colour or gradient; gradients go in defs."""
    if fill is None:
        return f'{attr}="none"'
    if isinstance(fill, str):
        out = f'{attr}="{fill[:7]}"'
        if len(fill) == 9 and fill[7:].lower() != "ff":
            out += f' {attr}-opacity="{int(fill[7:9], 16) / 255:.3f}"'
        return out
    gid = f"g{len(defs)}"
    stops = "".join(
        f'<stop offset="{float(p):.4f}" stop-color="{c[:7]}"'
        + (f' stop-opacity="{int(c[7:9], 16) / 255:.3f}"' if len(c) == 9 else "") + "/>"
        for p, c in fill["stops"])
    if fill["type"] == "radial":
        defs.append(f'<radialGradient id="{gid}" gradientUnits="userSpaceOnUse" cx="{w / 2:.3f}" cy="{h / 2:.3f}" '
                    f'r="{max(w, h) / 2:.3f}">{stops}</radialGradient>')
    else:
        a = math.radians(fill.get("angle", 0))
        half = (abs(w * math.cos(a)) + abs(h * math.sin(a))) / 2
        dx, dy = math.cos(a) * half, math.sin(a) * half
        defs.append(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{w / 2 - dx:.3f}" y1="{h / 2 - dy:.3f}" '
                    f'x2="{w / 2 + dx:.3f}" y2="{h / 2 + dy:.3f}">{stops}</linearGradient>')
    return f'{attr}="url(#{gid})"'


def _filter(effects, defs):
    """The layer's effects as one SVG filter (shadows under the layer, blur on it)."""
    if not effects:
        return ""
    fid = f"f{len(defs)}"
    parts, merge = [], []
    for i, e in enumerate(effects):
        if e["type"] not in ("shadow", "glow"):
            continue
        sd = max(float(e.get("size", 8)), 0) / 2
        dx, dy = (float(e.get("x", 0)), float(e.get("y", 0))) if e["type"] == "shadow" else (0, 0)
        col = e.get("colour") or ("#000000" if e["type"] == "shadow" else "#ffffff")
        parts.append(f'<feGaussianBlur in="SourceAlpha" stdDeviation="{sd:.3f}" result="b{i}"/>'
                     f'<feOffset in="b{i}" dx="{dx:.3f}" dy="{dy:.3f}" result="o{i}"/>'
                     f'<feFlood flood-color="{col[:7]}" flood-opacity="{float(e.get("opacity", 1)):.3f}"/>'
                     f'<feComposite operator="in" in2="o{i}" result="s{i}"/>')
        merge.append(f'<feMergeNode in="s{i}"/>')
    blur = sum(max(float(e.get("size", 8)), 0) / 2 for e in effects if e["type"] == "blur")
    if blur:
        parts.append(f'<feGaussianBlur in="SourceGraphic" stdDeviation="{blur:.3f}" result="src"/>')
    merge.append(f'<feMergeNode in="{"src" if blur else "SourceGraphic"}"/>')
    defs.append(f'<filter id="{fid}" x="-50%" y="-50%" width="200%" height="200%" color-interpolation-filters="sRGB">'
                + "".join(parts) + f'<feMerge>{"".join(merge)}</feMerge></filter>')
    return f' filter="url(#{fid})"'


def _picture(src):
    path = uploads.resolve(src.split(":", 1)[1] if src.startswith("upload:") else src)
    data = path.read_bytes()
    if data[:4] == b"RIFF" or data[:3] == b"GIF":     # WebP and GIF: PNG for desktop programs
        from PIL import Image
        buf = io.BytesIO()
        Image.open(io.BytesIO(data)).save(buf, "PNG")
        return "image/png", buf.getvalue()
    return ("image/jpeg" if data[:3] == b"\xff\xd8\xff" else "image/png"), data


def _layer(layer, defs, used, notes):
    if layer.get("hidden"):
        return ""
    t = layer["type"]
    attrs = ""
    if float(layer.get("opacity", 1)) < 1:
        attrs += f' opacity="{float(layer["opacity"]):.3f}"'
    if layer.get("blend", "normal") != "normal":
        attrs += f' style="mix-blend-mode:{layer["blend"]}"'
        notes.append(f"{layer.get('name') or t}: blend mode {layer['blend']} (browsers draw it; desktop programs may not)")
    if layer.get("effects"):
        notes.append(f"{layer.get('name') or t}: effects as SVG filters (browsers draw them; desktop programs may not)")
    attrs += _filter(layer.get("effects"), defs)
    name = f' id="{_q(layer.get("id", ""))}" data-name="{_q(layer.get("name", ""))}"'
    if t == "group":
        return f"<g{name}{attrs}>" + "".join(_layer(c, defs, used, notes) for c in layer.get("layers") or []) + "</g>"
    w, h = float(layer.get("w", 0)), float(layer.get("h", 0))
    x, y, r = float(layer.get("x", 0)), float(layer.get("y", 0)), float(layer.get("rotate", 0))
    move = f"translate({x:.3f} {y:.3f})" + (f" rotate({r:.3f} {w / 2:.3f} {h / 2:.3f})" if r else "")
    body = ""
    if t == "text":
        ps = layer.get("font") or fonts.DEFAULT
        font = R.make_font(ps, layer.get("size", 24))
        lines, lh = R.text_lines(layer, font)
        m = font.getMetrics()
        used.setdefault(ps, set()).update(layer.get("text", ""))
        info = fonts.all_fonts().get(ps) or {}
        fam = _q(info.get("family", ps))
        size = float(layer.get("size", 24))
        sp = float(layer.get("spacing", 0))
        fill = _paint(layer.get("fill", "#000000"), w, len(lines) * lh, defs)
        spans = []
        for k, (s, xs, lwid) in enumerate(lines):
            if not s:
                continue
            align = layer.get("align", "left")
            x0 = 0 if align == "left" else (w - lwid) / 2 if align == "centre" else w - lwid
            base = k * lh + (lh - (m.fDescent - m.fAscent)) / 2 - m.fAscent
            spans.append(f'<tspan x="{x0:.3f}" y="{base:.3f}">{_q(s)}</tspan>')
        body = (f'<text font-family="\'{_q(ps)}\', \'{fam}\'" font-size="{size:.3f}" font-weight="{info.get("weight", 400)}"'
                + (' font-style="italic"' if info.get("italic") else "")
                + (f' letter-spacing="{sp:.3f}"' if sp else "")
                + (f' {_paint(layer["stroke"], w, len(lines) * lh, defs, "stroke")} stroke-width="{2 * float(layer["stroke_width"]):.3f}"'
                   ' stroke-linejoin="round" paint-order="stroke"' if layer.get("stroke") and float(layer.get("stroke_width") or 0) > 0 else "")
                + f' xml:space="preserve" style="font-kerning:none" {fill}>' + "".join(spans) + "</text>")
    elif t == "image":
        mime, data = _picture(layer["src"])
        aspect = {"fill": "none", "cover": "xMidYMid slice", "contain": "xMidYMid meet"}[layer.get("fit", "fill")]
        flip = f' transform="translate({w:.3f} 0) scale(-1 1)"' if layer.get("flip") else ""
        body = (f'<image width="{w:.3f}" height="{h:.3f}" preserveAspectRatio="{aspect}"{flip} '
                f'href="data:{mime};base64,{base64.b64encode(data).decode()}"/>')
    elif t == "balloon":
        from . import design_balloon as B
        pieces = B.outline(layer)
        parts = []
        ew = float(layer.get("edge_width", 1.5))
        if layer.get("edge", "#111111") and ew > 0:
            dash = f' stroke-dasharray="{ew * 4:.2f} {ew * 3:.2f}"' if layer.get("shape") == "whisper" else ""
            parts += [f'<path d="{d}" fill="none" {_paint(layer.get("edge", "#111111"), w, h, defs, "stroke")} '
                      f'stroke-width="{2 * ew:.3f}" stroke-linejoin="round"{dash}/>' for d in pieces]
        parts += [f'<path d="{d}" {_paint(layer.get("bg", "#ffffff"), w, h, defs)}/>' for d in pieces]
        for tl in B.all_words(layer):   # its own words, then each linked part's
            lines, lh = R.text_lines(tl)
            tl["y"] += max(0.0, (tl["h"] - len(lines) * lh) / 2)
            parts.append(_layer(tl, defs, used, notes))
        body = "".join(parts)
    elif t == "panel":
        parts = []
        if layer.get("fill"):
            parts.append(f'<rect width="{w:.3f}" height="{h:.3f}" {_paint(layer["fill"], w, h, defs)}/>')
        if layer.get("src"):
            img = R.picture(layer["src"])
            iw, ih = img.width(), img.height()
            src, _ = R.panel_rects(iw, ih, w, h, layer.get("zoom", 1), layer.get("focus") or (0.5, 0.5))
            mime, data = _picture(layer["src"])
            parts.append(f'<svg width="{w:.3f}" height="{h:.3f}" viewBox="{src.x():.3f} {src.y():.3f} {src.width():.3f} {src.height():.3f}" '
                         f'preserveAspectRatio="none" overflow="hidden"><image width="{iw}" height="{ih}" '
                         f'href="data:{mime};base64,{base64.b64encode(data).decode()}"/></svg>')
        bw = float(layer.get("border_width", 4))
        if layer.get("border", "#000000") and bw > 0:
            parts.append(f'<rect x="{bw / 2:.3f}" y="{bw / 2:.3f}" width="{w - bw:.3f}" height="{h - bw:.3f}" fill="none" '
                         f'{_paint(layer.get("border", "#000000"), w, h, defs, "stroke")} stroke-width="{bw:.3f}"/>')
        body = "".join(parts)
    elif t == "shape":
        kind = layer.get("shape", "rect")
        fill = _paint(None if kind == "line" else layer.get("fill"), w, h, defs)
        stroke = ""
        if layer.get("stroke") and float(layer.get("stroke_width", 0)) > 0:
            stroke = " " + _paint(layer["stroke"], w, h, defs, "stroke") + f' stroke-width="{float(layer["stroke_width"]):.3f}"'
        elif kind == "line":
            stroke = f' stroke="{layer.get("fill") if isinstance(layer.get("fill"), str) else "#000000"}" stroke-width="2"'
        if kind == "ellipse":
            body = f'<ellipse cx="{w / 2:.3f}" cy="{h / 2:.3f}" rx="{w / 2:.3f}" ry="{h / 2:.3f}" {fill}{stroke}/>'
        elif kind == "line":
            body = f'<line x1="0" y1="0" x2="{w:.3f}" y2="{h:.3f}"{stroke}/>'
        elif kind == "path":
            vw, vh = layer.get("view") or [w, h]
            body = (f'<g transform="scale({w / (vw or 1):.6f} {h / (vh or 1):.6f})">'
                    f'<path d="{_q(layer.get("d", ""))}" {_paint(layer.get("fill"), vw, vh, defs)}{stroke}/></g>')
        else:
            rr = min(float(layer.get("radius", 0)), w / 2, h / 2)
            body = f'<rect width="{w:.3f}" height="{h:.3f}"' + (f' rx="{rr:.3f}"' if rr else "") + f" {fill}{stroke}/>"
    elif t == "vector":
        vw, vh = layer.get("view") or [w, h]
        body = (f'<g transform="scale({w / (vw or 1):.6f} {h / (vh or 1):.6f})">'
                + "".join(f'<path d="{_q(p.get("d", ""))}" {_paint(p.get("fill"), vw, vh, defs)}/>' for p in layer.get("paths") or [])
                + "</g>")
    return f'<g{name} transform="{move}"{attrs}>{body}</g>'


def _font_faces(used):
    """@font-face rules with each font subset to the letters used, as base64 TrueType."""
    from fontTools import subset
    from fontTools.ttLib import TTFont
    rules = []
    for ps, chars in used.items():
        try:
            font = TTFont(str(fonts.file_for(ps)))
        except ValueError:
            continue
        opts = subset.Options()
        opts.name_IDs = ["*"]
        opts.notdef_outline = True
        sub = subset.Subsetter(opts)
        sub.populate(text="".join(chars) + " ")
        sub.subset(font)
        buf = io.BytesIO()
        font.save(buf)
        rules.append(f"@font-face{{font-family:'{ps}';src:url(data:font/ttf;base64,{base64.b64encode(buf.getvalue()).decode()}) format('truetype')}}")
    return "".join(rules)


def svg(doc, page_id=None):
    """(SVG text, notes) for one page of the design (the trim, no bleed)."""
    page = designs.page_of(doc, page_id)
    w, h = float(page["width"]), float(page["height"])
    defs, used, notes = [], {}, []
    bg = ""
    if page.get("background"):
        bg = f'<rect width="{w:.3f}" height="{h:.3f}" {_paint(page["background"], w, h, defs)}/>'
    body = "".join(_layer(layer, defs, used, notes) for layer in page.get("layers") or [])
    style = _font_faces(used)
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.3f}" height="{h:.3f}" viewBox="0 0 {w:.3f} {h:.3f}">'
            f'<title>{_q(doc.get("name", ""))}: {_q(page.get("name", ""))}</title>'
            + (f"<style>{style}</style>" if style else "")
            + (f"<defs>{''.join(defs)}</defs>" if defs else ""))
    return head + bg + body + "</svg>", notes
