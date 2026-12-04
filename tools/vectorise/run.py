"""Vectorise: a picture traced into an SVG of flat-colour shapes (VTracer, MIT), with every
VTracer setting exposed plus the preparation that decides how editable the result is:

  - background: cut a flat background colour away (taken from the corners) before tracing;
  - smoothing: a median filter that removes noise and dithering, so fewer stray shapes;
  - scale: trace bigger (smoother curves) or smaller (fewer shapes); pixel art is scaled
    with hard pixels and traced as polygons, so each pixel stays a crisp square;
  - palette: reduce the picture to a few colours first (or to your own list), the step that
    turns thousands of near-identical shades into a handful of recolourable groups.

Output: the SVG (shapes grouped by colour when asked: one <g> per colour, so a recolour is
one attribute), a preview of the SVG next to the original, the palette with each colour's
share, and how close the SVG is to the original (mean colour difference, 0-255).
Reads {"inputs", "outdir"} on stdin (docs/PLUGINS.md).
"""
import io
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

PRESETS = {   # applied to settings left at their default (VTracer's and OpenVector's)
    "flat": {"palette": 16, "smooth": 3, "filter_speckle": 8, "layer_difference": 24, "group": "yes",
             "ov_category": "2", "ov_palette_mode": "1", "ov_colours": 12},
    "illustration": {"palette": 48, "smooth": 3, "filter_speckle": 4, "layer_difference": 16,
                     "ov_settings": "advanced", "ov_colours": 24, "ov_complexity": 6, "ov_smoothness": 6},
    "pixel": {"scale": 8, "mode": "polygon", "filter_speckle": 0, "palette": 0, "smooth": 0, "corner_threshold": 0, "group": "yes",
              "ov_category": "2", "ov_quality": "0", "ov_antialias": "no", "ov_smooth_antialias": "no"},
    "lineart": {"colormode": "binary", "smooth": 3, "filter_speckle": 6, "mode": "spline",
                "ov_palette_mode": "1", "ov_colours": 2},
    "detailed": {"palette": 0, "smooth": 0, "filter_speckle": 2, "color_precision": 8, "layer_difference": 6,
                 "ov_category": "0", "ov_quality": "0", "ov_palette_mode": "2"},
}
_TAG = re.compile(r"<path\b([^>]*)/?>")
_ATTR = re.compile(r'(\w+)="([^"]*)"')
_TOKEN = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def say(line):
    print(line, file=sys.stderr, flush=True)


def settings(i, spec):
    """Inputs with the preset applied to every setting the user left at its default."""
    out = dict(i)
    for k, v in PRESETS.get(i.get("preset", "none"), {}).items():
        if k in spec and i.get(k) == spec[k].get("default"):
            out[k] = v
    return out


def cut_background(img, tolerance):
    """The corners' colour (their median) made transparent where it reaches in from the edges
    (a flood fill): the same colour inside the subject (a black cloak on black) stays."""
    a = np.asarray(img).astype(np.int16)
    h, w = a.shape[:2]
    k = max(2, min(h, w) // 50)
    corners = np.concatenate([a[:k, :k].reshape(-1, 4), a[:k, -k:].reshape(-1, 4), a[-k:, :k].reshape(-1, 4), a[-k:, -k:].reshape(-1, 4)])
    key = np.median(corners[:, :3], axis=0)
    from scipy import ndimage
    near = np.abs(a[..., :3] - key).max(axis=2) <= tolerance
    lab, _ = ndimage.label(near)
    edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    bg = np.isin(lab, edge[edge > 0])
    out = a.copy()
    out[..., 3] = np.where(bg, 0, out[..., 3])
    return Image.fromarray(out.astype(np.uint8), "RGBA"), "#%02x%02x%02x" % tuple(int(c) for c in key)


def hexes(text):
    found = re.findall(r"#?([0-9a-fA-F]{6})\b", text or "")
    return [tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) for h in found]


def reduce_colours(img, n, own):
    """The visible pixels mapped to n colours (median cut refined by k-means), or to the
    nearest of your own colours; transparency kept as it is."""
    rgb, alpha = img.convert("RGB"), img.getchannel("A")
    if own:
        pal = np.array(own, dtype=np.int32)
        px = np.asarray(rgb).astype(np.int32)
        d = ((px[:, :, None, :] - pal[None, None]) ** 2).sum(-1)
        mapped = pal[d.argmin(-1)].astype(np.uint8)
        rgb = Image.fromarray(mapped, "RGB")
    else:
        q = rgb.quantize(colors=n, method=Image.Quantize.MEDIANCUT, kmeans=4, dither=Image.Dither.NONE)
        rgb = q.convert("RGB")
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


def moved(d, dx, dy):
    """Path data with its translate() folded in (VTracer writes absolute M, L, C, Z)."""
    out, axis = [], 0
    for tok in _TOKEN.findall(d):
        if tok.isalpha():
            out.append(tok.upper())
            axis = 0
            continue
        v = float(tok) + (dx if axis == 0 else dy)
        axis ^= 1
        out.append(f"{v:.2f}".rstrip("0").rstrip("."))
    return " ".join(out)


def render(svg_text, w, h):
    """The SVG drawn at w x h (skia), as RGBA."""
    import skia
    dom = skia.SVGDOM.MakeFromStream(skia.MemoryStream(svg_text.encode()))
    dom.setContainerSize(skia.Size(w, h))
    surface = skia.Surface.MakeRaster(skia.ImageInfo.Make(w, h, skia.kRGBA_8888_ColorType, skia.kUnpremul_AlphaType))
    dom.render(surface.getCanvas())
    return Image.fromarray(surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kUnpremul_AlphaType), "RGBA")


def on_grey(img):
    g = Image.new("RGBA", img.size, (128, 128, 128, 255))
    g.alpha_composite(img)
    return np.asarray(g.convert("RGB")).astype(np.int16)


def trace_vtracer(img, i, palette_rgb, group, W, H):
    """VTracer 1.0: fast, every setting of its own (colormode picks its clustering: colour clusters,
    black and white, or watershed regions). Returns the SVG text and its (d, fill) paths."""
    import vtracer
    hierarchical = "cutout" if group else i.get("hierarchical", "stacked")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    clustering = {"color": "color-cluster", "binary": "bw", "watershed": "watershed"}[i.get("colormode", "color")]
    config = vtracer.Config(
        clustering=clustering, hierarchical=hierarchical,
        mode=i.get("mode", "spline"), filter_speckle=int(i.get("filter_speckle", 4)),
        color_precision=int(i.get("color_precision", 6)), layer_difference=int(i.get("layer_difference", 16)),
        corner_threshold=int(i.get("corner_threshold", 60)), length_threshold=float(i.get("length_threshold", 4.0)),
        max_iterations=int(i.get("max_iterations", 10)), splice_threshold=int(i.get("splice_threshold", 45)),
        path_precision=int(i.get("path_precision", 3)),
        watershed_detail=int(i.get("watershed_detail", 128)),
        simplify=float(i["simplify"]) if float(i.get("simplify", 0) or 0) > 0 else None,
        max_colors=int(i["max_colors"]) if int(i.get("max_colors", 0) or 0) > 0 else None,
        optimize=0)   # plain absolute paths: the shapes are read back below
    raw = vtracer.convert_bytes(buf.getvalue(), config, "png")
    paths = []
    for tag in _TAG.findall(raw):
        a = dict(_ATTR.findall(tag))
        if not a.get("d"):
            continue
        dx = dy = 0.0
        if m := re.match(r"translate\(([-\d.]+)[ ,]+([-\d.]+)\)", a.get("transform", "")):
            dx, dy = float(m.group(1)), float(m.group(2))
        fill = a.get("fill", "#000000").lower()
        if palette_rgb is not None and len(palette_rgb):
            # VTracer averages each shape's pixels into a new shade: snap it back to the palette
            c = np.array([int(fill[k:k + 2], 16) for k in (1, 3, 5)])
            fill = "#%02x%02x%02x" % tuple(palette_rgb[((palette_rgb - c) ** 2).sum(1).argmin()])
        paths.append((moved(a["d"], dx, dy), fill))
    if not paths:
        raise SystemExit("Nothing to trace: the picture is empty (or all background).")
    order = colour_order(paths)
    head = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {img.width} {img.height}">\n'
    if group:
        # cut-out shapes never overlap, so gathering them by colour keeps the look
        body = "".join(f'<g id="colour-{n + 1:02d}" fill="{c}">\n' + "".join(f'<path d="{d}"/>\n' for d, f in paths if f == c) + "</g>\n"
                       for n, c in enumerate(order))
    else:
        body = "".join(f'<path d="{d}" fill="{f}"/>\n' for d, f in paths)
    return head + body + "</svg>\n", paths, [], {}


YES = lambda v: str(v).lower() in ("yes", "true", "1")   # noqa: E731


def trace_openvector(img, i, outdir, own, W, H):
    """OpenVector: one trace by its engine, saved in each format asked for. Returns the SVG text
    (sized in pixels, not the print points it writes), its paths, the extra files and its report."""
    import subprocess
    src = outdir / "_source.png"
    img.save(src)
    adv = i.get("ov_settings", "auto") == "advanced" or bool(own)
    c = {"backgroundMode": 0 if i.get("ov_background", "preserve") == "preserve" else 1}
    if adv:
        c.update(advanced=True, colorCount=int(i.get("ov_colours", 12)) or 12,
                 sensitivity=int(i.get("ov_sensitivity", 1)), antiAlias=YES(i.get("ov_antialias", "yes")),
                 complexity=int(i.get("ov_complexity", 5)), minimumPixels=int(i.get("ov_minimum_pixels", 0)),
                 artifactRejection=int(i.get("ov_artifacts", 1)), clusterColors=YES(i.get("ov_cluster", "yes")),
                 smoothness=int(i.get("ov_smoothness", 6)), detectCorners=YES(i.get("ov_corners", "yes")),
                 curveComplexity=int(i.get("ov_curves", 6)), smoothingAntiAlias=YES(i.get("ov_smooth_antialias", "yes")),
                 paletteMode=1)
        c["colorCount"] = max(2, min(24, c["colorCount"]))
        if own:   # exactly these colours (normalised BGRA), no palette search
            c.update(paletteMode=0, palette=[x for r, g, b in own for x in (b / 255, g / 255, r / 255, 1.0)])
    else:
        c.update(category=int(i.get("ov_category", 3)), quality=int(i.get("ov_quality", 3)),
                 paletteMode=int(i.get("ov_palette_mode", 3)), colorCount=min(12, int(i.get("ov_colours", 0))))
        if c["colorCount"] and c["paletteMode"] == 3:
            c["paletteMode"] = 1   # a count means a fixed palette
    formats = ["svg"] + [f for f in (i.get("formats") or []) if f in ("pdf", "eps", "ai", "dxf") and f != "svg"]
    job = {"image": str(src), "outdir": str(outdir), "controls": c, "shrink": YES(i.get("ov_shrink", "no")), "formats": formats,
           "export": {"layout": i.get("ov_layout", "grouped-cutouts"), "thinStroke": YES(i.get("ov_thin_stroke", "no")),
                      "curveMode": i.get("ov_dxf", "dense-lines")}}
    say("tracing with OpenVector" + (" (advanced settings)" if adv else " (automatic choices)"))
    r = subprocess.run(["node", str(Path(__file__).parent / "openvector.mjs")], input=json.dumps(job), capture_output=True, text=True,
                       env={**__import__("os").environ, "PATH": "/opt/homebrew/bin:/usr/local/bin:" + __import__("os").environ.get("PATH", "")})
    src.unlink(missing_ok=True)
    if r.returncode:
        raise SystemExit("OpenVector: " + (r.stderr.strip().splitlines() or ["failed"])[-1][-600:])
    report = json.loads(r.stdout.strip().splitlines()[-1])
    svg = (outdir / "vector.svg").read_text()
    # it sizes the SVG in print points (72 per inch); pixels keep it the picture's own size on screen
    svg = re.sub(r'width="[\d.]+pt" height="[\d.]+pt"', f'width="{W}" height="{H}"', svg, count=1)
    paths = [(d, f.lower()) for f, d in re.findall(r'<path[^>]*?fill="(#[0-9a-fA-F]{6})"[^>]*?d="([^"]*)"', svg)]
    paths += [(d, f.lower()) for d, f in re.findall(r'<path[^>]*?d="([^"]*)"[^>]*?fill="(#[0-9a-fA-F]{6})"', svg)]
    return svg, paths, [f for f in report["files"] if f != "vector.svg"], report


def colour_order(paths):
    count = {}
    for _, f in paths:
        count[f] = count.get(f, 0) + 1
    return sorted(count, key=lambda c: -count[c])


def main():
    job = json.loads(sys.stdin.read())
    spec = json.loads((Path(__file__).parent / "tool.json").read_text())["inputs"]
    i, outdir = settings(job["inputs"], spec), Path(job["outdir"])
    started = time.time()
    src = Image.open(i["image"]).convert("RGBA")
    W, H = src.size
    img = src
    notes = []
    if i.get("background") == "corners":
        img, key = cut_background(img, int(i.get("bg_tolerance", 24)))
        notes.append(f"background {key} cut away")
    if int(i.get("smooth", 0)) >= 3:
        k = int(i["smooth"]) | 1
        rgb = img.convert("RGB").filter(ImageFilter.MedianFilter(k))
        rgb.putalpha(img.getchannel("A"))
        img = rgb
    scale = min(float(i.get("scale", 1)), int(i.get("max_side", 2048)) / max(W, H))
    if abs(scale - 1) > 1e-3:
        hard = i.get("resample") == "nearest" or i.get("preset") == "pixel"
        img = img.resize((max(1, round(W * scale)), max(1, round(H * scale))), Image.NEAREST if hard else Image.LANCZOS)
    t = int(i.get("alpha_cut", 128))
    img.putalpha(img.getchannel("A").point(lambda a: 255 if a >= t else 0))   # soft edges would trace as rings
    own = hexes(i.get("own_palette"))
    engine = i.get("engine", "openvector")
    palette_rgb = None
    n = int(i.get("palette", 0))
    if engine == "vtracer" and (own or n >= 2):
        img = reduce_colours(img, n, own)
        px = np.asarray(img)
        palette_rgb = np.unique(px[px[..., 3] > 0][:, :3], axis=0).astype(np.int32)
        notes.append(f"{len(palette_rgb)} colours before tracing")
    group = i.get("group") == "yes"
    say(f"tracing {img.width} x {img.height}" + (f" ({', '.join(notes)})" if notes else ""))
    if engine == "openvector":
        svg, paths, extra, ov = trace_openvector(img, i, outdir, own, W, H)
        st = ov.get("settings") or {}
        kind = {0: "a photograph", 1: "blended artwork (gradients kept)", 2: "flat artwork", 3: "auto"}.get(st.get("category"), "?")
        notes.append(f"OpenVector read it as {kind}" + (f", {ov['paletteCount']} base colours" if st.get("advanced") or st.get("category") == 2 else ""))
    else:
        svg, paths, extra, ov = trace_vtracer(img, i, palette_rgb, group, W, H)
    order = colour_order(paths)
    count = {c: 0 for c in order}
    for _, f in paths:
        count[f] += 1
    (outdir / "vector.svg").write_text(svg)
    say("checking against the original")
    drawn = render(svg, W, H)
    a, b = on_grey(src), on_grey(drawn)
    seen = (np.asarray(src.getchannel("A")) > 0) | (np.asarray(drawn.getchannel("A")) > 0)
    diff = float(np.abs(a - b).mean(axis=2)[seen].mean()) if seen.any() else 0.0
    pv = Image.new("RGBA", (W * 2 + 16, H), (128, 128, 128, 255))
    pv.alpha_composite(src, (0, 0))
    pv.alpha_composite(drawn, (W + 16, 0))
    k = min(1.0, 2400 / pv.width)
    pv.convert("RGB").resize((round(pv.width * k), round(pv.height * k)), Image.LANCZOS).save(outdir / "compare.jpg", quality=90)
    drawn.save(outdir / "vector.png")
    palette = [{"colour": c, "shapes": count[c]} for c in order]
    (outdir / "palette.json").write_text(json.dumps(palette, indent=1))
    size = len(svg.encode())
    verdict = ("easy to edit by hand" if len(paths) < 600 and len(order) <= 32 else
               "editable by colour (scripted recolours), heavy by hand" if len(order) <= 64 else
               "a faithful copy, not practical to edit: lower the colours")
    print(json.dumps({"files": ["vector.svg", "compare.jpg", "vector.png", "palette.json"] + extra,
                      "text": f"{engine}: {len(paths)} shapes in {len(order)} colours, {size / 1024:.0f} KB; {verdict}", "data": {
                          "engine": engine, "shapes": len(paths), "colours": len(order), "svg_kb": round(size / 1024, 1),
                          "difference": round(diff, 1), "traced_size": [img.width, img.height], "notes": notes,
                          "openvector_settings": {k: v for k, v in (ov.get("settings") or {}).items() if k not in ("palette", "background")},
                          "took_seconds": round(time.time() - started, 1)}}))


if __name__ == "__main__":
    main()
