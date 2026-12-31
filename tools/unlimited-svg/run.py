"""Redraw as vector: Unlimited-SVG (Baidu, MIT; Xylolabs' MLX 8-bit build) redraws a picture as
a small SVG illustration whose shapes come in groups named by part (face, back-hair, coat,
street-level, neon-signs ...), each drawn whole under what covers it.

Redraw area (mode "area"): two clicks on an earlier result's try-<n>.png pick a rectangle; that
part of the run's prepared picture is cropped, redrawn on its own and set into the earlier SVG
(old shapes clipped out of the area, the new drawing in a nested <svg> with its own ids), as
Unlimited SVG Studio (fffiloni, MIT) does. The rest of the drawing is untouched.

Still being learnt (2026-12-04): every preparation step is its own setting instead of a preset
per kind of picture, each run saves its settings beside its results (settings.json), and one
run can make several tries (seeds, or a temperature sweep) to compare side by side.

This script runs in ForgeHorde's environment (preparation, previews with skia, the part sheets);
the model runs in its own MLX environment through generate.py, loaded once for every try.
Reads {"inputs", "outdir"} on stdin (docs/PLUGINS.md).
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / ".cache" / "envs" / "unlimited-svg-mlx" / "bin" / "python"
# Xylolabs' 8-bit MLX build (MIT). The 4-bit build was tried on 2026-12-04 and dropped: on the
# noodle bar it lost the main sign in both tries, needed 20k tokens a try against 16-17k, and
# saved only about 1 GB of peak memory (5.7 against 6.8 GB).
MODEL = ROOT / ".cache" / "models" / "unlimited-svg-mlx-8bit"
SIZE = 2048          # the model's one view
NS = "http://www.w3.org/2000/svg"
COLOURS = {"white": (255, 255, 255), "grey": (127, 127, 127), "black": (0, 0, 0)}
ET.register_namespace("", NS)   # written back without prefixes, which skia needs
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
SHAPES = ("path", "rect", "circle", "ellipse", "polygon", "polyline", "line", "use")


def say(text):
    print(text, file=sys.stderr, flush=True)


def prepare(path, i):
    """The picture as the model will see it: transparency flattened, optionally cropped to the
    subject with a margin, scaled into one 2048 x 2048 view and padded."""
    im = ImageOps.exif_transpose(Image.open(path))
    flat_on = COLOURS[i.get("transparency", "white")]
    if im.mode in ("RGBA", "LA", "PA", "P") or "transparency" in im.info:
        rgba = im.convert("RGBA")
        alpha = rgba.getchannel("A")
        im = Image.new("RGB", rgba.size, flat_on)
        im.paste(rgba, mask=alpha)
    else:
        alpha = None
        im = im.convert("RGB")
    if i.get("crop") == "subject":
        if alpha is not None and alpha.getbbox():
            box = alpha.point(lambda a: 255 if a > 16 else 0).getbbox()
        else:   # no transparency: what differs from the corners' colour
            a = np.asarray(im).astype(np.int16)
            key = np.median(np.concatenate([a[:4, :4], a[:4, -4:], a[-4:, :4], a[-4:, -4:]]).reshape(-1, 3), axis=0)
            ys, xs = np.nonzero(np.abs(a - key).max(axis=2) > 24)
            box = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1) if len(xs) else None
        if box:
            im = im.crop(box)
    margin = float(i.get("margin", 0)) / 100
    if margin > 0:
        mx_, my_ = round(im.width * margin), round(im.height * margin)
        framed = Image.new("RGB", (im.width + 2 * mx_, im.height + 2 * my_), flat_on)
        framed.paste(im, (mx_, my_))
        im = framed
    method = Image.Resampling.NEAREST if i.get("scaling") == "pixels" else Image.Resampling.BICUBIC
    return ImageOps.pad(im, (SIZE, SIZE), method=method, color=COLOURS[i.get("pad", "grey")])


def area_source(image_path, i):
    """For Redraw area: the earlier run (folder), the base try's number and the scale from the
    clicked picture to the 2048 frame. The picture must be one of this tool's earlier results:
    a try-<n>.png (the try to edit) or its prepared.png (with base_try)."""
    p = Path(image_path)
    folder = p.parent
    if not (folder / "prepared.png").exists() or not (folder / "settings.json").exists():
        raise SystemExit("Redraw area works on an earlier Redraw as vector result: pick its try-<n>.png "
                         "(or its prepared.png) as the picture, then click two corners of the area.")
    m = re.fullmatch(r"try-(\d+)\.png", p.name)
    base = int(m.group(1)) if m else int(i.get("base_try", 1))
    if not (folder / f"try-{base}.svg").exists():
        raise SystemExit(f"That run has no try-{base}.svg to edit.")
    with Image.open(p) as im:
        return folder, base, SIZE / im.width


def region(points, scale):
    """Two clicks -> (x0, y0, x1, y1) in the 2048 frame, at least 64 px each way."""
    if not points or len(points) < 2:
        raise SystemExit("Click two opposite corners of the area to redraw.")
    (ax, ay), (bx, by) = [(p[0] * scale, p[1] * scale) for p in points[:2]]
    x0, x1 = sorted((max(0, min(SIZE, ax)), max(0, min(SIZE, bx))))
    y0, y1 = sorted((max(0, min(SIZE, ay)), max(0, min(SIZE, by))))
    if x1 - x0 < 64 or y1 - y0 < 64:
        raise SystemExit("The area is too small: make it at least 64 px each way (on the 2048 px frame).")
    return round(x0), round(y0), round(x1), round(y1)


def view_box(root):
    vb = [float(v) for v in re.split(r"[ ,]+", (root.get("viewBox") or "0 0 1024 1024").strip())]
    return vb if len(vb) == 4 else [0, 0, 1024, 1024]


def compose(base_svg, patch_svg, box, crop_size, tag):
    """The base SVG with the box (2048-frame px) cut out of every part and the patch's drawing of
    that area set into it: a nested <svg> showing only the part of the patch's view that holds
    the crop (the padding is left out), its ids prefixed so nothing clashes. Everything stays
    editable SVG; the new area is its own group (`tag`) drawn over the rest."""
    ET.register_namespace("", NS)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    patch_svg = re.sub(r'\bid="([^"]+)"', lambda m: f'id="{tag}-{m.group(1)}"', patch_svg)
    patch_svg = re.sub(r"url\(#([^)]+)\)", lambda m: f"url(#{tag}-{m.group(1)})", patch_svg)
    patch_svg = re.sub(r'href="#([^"]+)"', lambda m: f'href="#{tag}-{m.group(1)}"', patch_svg)
    base, patch = ET.fromstring(base_svg), ET.fromstring(patch_svg)
    bx, by, bw, bh = view_box(base)
    k = bw / SIZE   # 2048 frame -> base units
    x0, y0, x1, y1 = box
    rx, ry, rw, rh = bx + x0 * k, by + y0 * k, (x1 - x0) * k, (y1 - y0) * k
    # where the crop sits inside the patch's own 2048 view (fitted and centred on the padding)
    cw, ch = crop_size
    s = SIZE / max(cw, ch)
    px, py, pw, ph = view_box(patch)
    pk = pw / SIZE
    content = (px + (SIZE - cw * s) / 2 * pk, py + (SIZE - ch * s) / 2 * pk, cw * s * pk, ch * s * pk)

    defs = base.find(f"{{{NS}}}defs")
    if defs is None:
        defs = ET.Element(f"{{{NS}}}defs")
        base.insert(0, defs)
    clip_id = f"{tag}-outside"
    clip = ET.SubElement(defs, f"{{{NS}}}clipPath", {"id": clip_id})
    ET.SubElement(clip, f"{{{NS}}}path", {"clip-rule": "evenodd", "d":
        f"M{bx} {by}H{bx + bw}V{by + bh}H{bx}Z M{rx:.2f} {ry:.2f}h{rw:.2f}v{rh:.2f}h{-rw:.2f}Z"})
    holder = part_holder(base)
    for child in list(holder):
        if local(child.tag) in ("defs", "title", "desc", "style"):
            continue
        if child.get("clip-path") or child.get("transform"):
            # already clipped, or moved (a clip on it would move too): wrap it so the clip holds
            wrap = ET.Element(f"{{{NS}}}g", {"clip-path": f"url(#{clip_id})"})
            holder.insert(list(holder).index(child), wrap)
            holder.remove(child)
            wrap.append(child)
        else:
            child.set("clip-path", f"url(#{clip_id})")
    inside = ET.SubElement(defs, f"{{{NS}}}clipPath", {"id": f"{tag}-inside"})   # some renderers (skia) ignore
    ET.SubElement(inside, f"{{{NS}}}rect", {"x": f"{rx:.2f}", "y": f"{ry:.2f}",      # a nested svg's overflow clip
                                            "width": f"{rw:.2f}", "height": f"{rh:.2f}"})
    group = ET.SubElement(holder, f"{{{NS}}}g", {"id": tag, "clip-path": f"url(#{tag}-inside)"})
    nested = ET.SubElement(group, f"{{{NS}}}svg", {
        "x": f"{rx:.2f}", "y": f"{ry:.2f}", "width": f"{rw:.2f}", "height": f"{rh:.2f}",
        "viewBox": " ".join(f"{v:.2f}" for v in content), "preserveAspectRatio": "none", "overflow": "hidden"})
    for child in list(patch):
        nested.append(child)
    return ET.tostring(base, encoding="unicode")


def ellipses_as_paths(svg_text):
    """The SVG with every <ellipse> written as the same shape in a <path>, for previews only.
    Skia's SVG reader fills an ellipse black when its fill is a gradient sized to the shape;
    paths and circles come out right."""
    if "ellipse" not in svg_text:
        return svg_text
    root = ET.fromstring(svg_text)
    for e in root.iter():
        if local(e.tag) != "ellipse":
            continue
        try:
            cx, cy = float(e.get("cx", 0)), float(e.get("cy", 0))
            rx, ry = (float(e.get(k, e.get(other, 0))) for k, other in (("rx", "ry"), ("ry", "rx")))
        except ValueError:   # a unit or a percentage: left as it is
            continue
        if rx <= 0 or ry <= 0:
            continue
        for k in ("cx", "cy", "rx", "ry"):
            e.attrib.pop(k, None)
        e.tag = e.tag.replace("ellipse", "path")
        e.set("d", f"M{cx + rx} {cy}A{rx} {ry} 0 0 1 {cx - rx} {cy}A{rx} {ry} 0 0 1 {cx + rx} {cy}Z")
    return ET.tostring(root, encoding="unicode")


def render(svg_text, w, h):
    """The SVG drawn at w x h (skia), as RGB on white."""
    import skia
    dom = skia.SVGDOM.MakeFromStream(skia.MemoryStream(ellipses_as_paths(svg_text).encode()))
    dom.setContainerSize(skia.Size(w, h))
    surface = skia.Surface.MakeRaster(skia.ImageInfo.Make(w, h, skia.kRGBA_8888_ColorType, skia.kUnpremul_AlphaType))
    surface.getCanvas().clear(skia.ColorWHITE)
    dom.render(surface.getCanvas())
    return Image.fromarray(surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType,
                                                               alphaType=skia.kUnpremul_AlphaType), "RGBA").convert("RGB")


def local(tag):
    return tag.rsplit("}", 1)[-1]


def part_holder(root):
    """The element whose children are the named parts: the root, or a single wrapping <g>."""
    node = root
    while True:
        kids = [c for c in node if local(c.tag) == "g"]
        named = [c for c in kids if c.get("id")]
        if len(named) >= 2 or len(kids) != 1:
            return node
        node = kids[0]


def describe(svg_text):
    root = ET.fromstring(svg_text)
    holder = part_holder(root)
    parts = [{"name": c.get("id"), "shapes": sum(local(e.tag) in SHAPES for e in c.iter())}
             for c in holder if local(c.tag) == "g" and c.get("id")]
    return {"shapes": sum(local(e.tag) in SHAPES for e in root.iter()),
            "gradients": sum(local(e.tag) in ("linearGradient", "radialGradient") for e in root.iter()),
            "reused": sum(local(e.tag) == "symbol" for e in root.iter()) + sum(
                1 for d in root.iter() if local(d.tag) == "defs" for g in d if local(g.tag) == "g"),
            "parts": parts}


def part_sheet(svg_text, out, tile=256):
    """Every named part drawn alone (the defs kept), so what each group holds can be judged."""
    names = [p["name"] for p in describe(svg_text)["parts"]]
    if not names:
        return 0
    cols = min(6, len(names))
    rows = (len(names) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tile, rows * (tile + 18)), (40, 40, 40))
    draw = ImageDraw.Draw(sheet)
    for k, name in enumerate(names):
        root = ET.fromstring(svg_text)
        holder = part_holder(root)
        for c in list(holder):
            if local(c.tag) == "g" and c.get("id") and c.get("id") != name:
                holder.remove(c)
        im = render(ET.tostring(root, encoding="unicode"), 1024, 1024)
        ink = np.nonzero((np.asarray(im) < 250).any(axis=2))
        if len(ink[0]):   # zoom to the part: a square round what it draws, with a little room
            y0, y1, x0, x1 = ink[0].min(), ink[0].max(), ink[1].min(), ink[1].max()
            side = max(y1 - y0, x1 - x0, 64) * 1.15
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            left, top, s = round(cx - side / 2), round(cy - side / 2), round(side)
            square = Image.new("RGB", (s, s), "white")   # white where the square runs past the picture
            square.paste(im, (-left, -top))
            im = square
        im = im.resize((tile, tile), Image.LANCZOS)
        x, y = (k % cols) * tile, (k // cols) * (tile + 18)
        sheet.paste(im, (x, y))
        draw.text((x + 4, y + tile + 3), name, fill="white")
    sheet.save(out, quality=88)
    return len(names)


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    started = time.time()
    if not PYTHON.exists() or not (MODEL / "model.safetensors").exists():
        raise SystemExit(f"Unlimited-SVG is not installed: needs {PYTHON} (mlx-vlm 0.8.1) and the model in {MODEL}.")

    area = i.get("mode") == "area"
    if area:   # a rectangle of an earlier result, redrawn from that run's prepared picture
        folder, base_try, scale = area_source(i["image"], i)
        box = region(i.get("region"), scale)
        prepared = Image.open(folder / "prepared.png").convert("RGB")   # the full frame, so this result can be edited again
        crop = prepared.crop(box)
        method = Image.Resampling.NEAREST if i.get("scaling") == "pixels" else Image.Resampling.BICUBIC
        ImageOps.pad(crop, (SIZE, SIZE), method=method, color=COLOURS[i.get("pad", "grey")]).save(outdir / "area-input.png")
        base_svg = (folder / f"try-{base_try}.svg").read_text(encoding="utf-8")
        say(f"Redrawing {box[2] - box[0]} x {box[3] - box[1]} px at ({box[0]}, {box[1]}) of {folder.name} try {base_try}")
    else:
        prepared = prepare(i["image"], i)
    prepared.save(outdir / "prepared.png")
    count, seed = int(i.get("tries", 1)), int(i.get("seed", 1))
    t0, step = float(i.get("temperature", 0.6)), float(i.get("temperature_step", 0))
    tries = [{"seed": seed + n, "temperature": round(max(0.0, t0 + n * step), 3)} for n in range(count)]
    say(f"{count} {'try' if count == 1 else 'tries'}: " + ", ".join(f"seed {t['seed']} at {t['temperature']}" for t in tries))

    work = {"model": str(MODEL), "image": str(outdir / ("area-input.png" if area else "prepared.png")), "outdir": str(outdir),
            "tries": tries, "max_tokens": int(i.get("max_tokens", 30000)), "retries": int(i.get("retries", 2)),
            "on_loop": i.get("on_loop", "continue")}
    proc = subprocess.Popen([str(PYTHON), "-I", str(Path(__file__).with_name("generate.py"))], cwd=outdir,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            env=dict(os.environ, PYTHONUNBUFFERED="1"))
    proc.stdin.write(json.dumps(work))
    proc.stdin.close()
    tail = []
    for line in proc.stderr:
        line = line.rstrip()
        if not line or "Warning" in line or "warn(" in line:
            continue
        tail = (tail + [line])[-12:]
        if not line.startswith(("Fetching", "Loading weights")):
            say(line)
    out = proc.stdout.read().strip().splitlines()
    if proc.wait() != 0 or not out:
        raise SystemExit("Unlimited-SVG stopped:\n" + "\n".join(tail))
    report = json.loads(out[-1])

    say("Drawing previews and part sheets")
    ref = prepared.resize((1024, 1024), Image.LANCZOS)
    files, results, tiles = ["compare.jpg"], [], [("prepared input", ref)]
    if area:
        marked = ref.copy()
        draw = ImageDraw.Draw(marked)   # dark and light rings: visible over neon and over dark art alike
        x0, y0, x1, y1 = (v / 2 for v in box)
        draw.rectangle([x0 - 6, y0 - 6, x1 + 6, y1 + 6], outline=(0, 0, 0), width=4)
        draw.rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], outline=(80, 255, 140), width=4)
        tiles = [("area to redraw", marked), (f"before (try {base_try})", render(base_svg, 1024, 1024))]
        files.append("area-input.png")
    for n in range(1, count + 1):
        svg_path = outdir / f"try-{n}.svg"
        if area and svg_path.exists():   # the model's drawing of the area, set into the earlier SVG
            patch = svg_path.read_text(encoding="utf-8")
            (outdir / f"area-{n}.svg").write_text(patch, encoding="utf-8")
            svg_path.write_text(compose(base_svg, patch, box, crop.size, f"redrawn-area-{n}"), encoding="utf-8")
            files.append(f"area-{n}.svg")
        attempts = [a for a in report["attempts"] if a["try"] == n]
        entry = {"try": n, "attempts": attempts}
        if svg_path.exists():
            svg = svg_path.read_text(encoding="utf-8")
            drawn = render(svg, 1024, 1024)
            drawn.save(outdir / f"try-{n}.png")
            info = describe(svg)
            sheet = part_sheet(svg, outdir / f"parts-{n}.jpg")
            entry.update(info, svg_kb=round(len(svg.encode()) / 1024, 1))
            files += [f"try-{n}.svg", f"try-{n}.png"] + ([f"parts-{n}.jpg"] if sheet else [])
            ok = attempts[-1]
            tiles.append((f"try {n}: seed {ok['seed']}, t {ok['temperature']}, {info['shapes']} shapes, {len(info['parts'])} parts", drawn))
        results.append(entry)
        if svg_path.exists():   # the raw output is only kept for a try that failed
            (outdir / f"try-{n}.txt").unlink(missing_ok=True)

    tile = 512
    cmp_ = Image.new("RGB", (tile * len(tiles), tile + 22), (40, 40, 40))
    d = ImageDraw.Draw(cmp_)
    for k, (label, im) in enumerate(tiles):
        cmp_.paste(im.resize((tile, tile), Image.LANCZOS), (k * tile, 22))
        d.text((k * tile + 6, 5), label, fill="white")
    cmp_.save(outdir / "compare.jpg", quality=88)

    record = {"settings": {k: v for k, v in i.items() if k != "image"}, "model": "Xylolabs/Unlimited-SVG-MLX-8bit",
              "area": {"from": str(folder), "base_try": base_try, "box_2048": box} if area else None,
              "tries": results, "peak_gb": report.get("peak_gb"), "took_seconds": round(time.time() - started, 1)}
    (outdir / "settings.json").write_text(json.dumps(record, indent=1))
    files += ["prepared.png", "settings.json"]
    files += [f"try-{n}.txt" for n in range(1, count + 1) if (outdir / f"try-{n}.txt").exists()]   # failed tries' raw output

    good = [r for r in results if "shapes" in r]
    text = "; ".join(f"try {r['try']}: {r['shapes']} shapes in {len(r['parts'])} parts ({', '.join(p['name'] for p in r['parts'][:8])}"
                     + ("..." if len(r["parts"]) > 8 else "") + ")" if "shapes" in r else
                     f"try {r['try']}: no SVG ({r['attempts'][-1]['outcome']})" for r in results)
    if not good:
        raise SystemExit("No try gave a complete SVG: " + text)
    print(json.dumps({"files": files, "text": text, "data": {
        "model": "Unlimited-SVG (MLX 8-bit)", "model_licence": "MIT", "tries": results,
        "peak_gb": report.get("peak_gb"), "took_seconds": record["took_seconds"]}}))


if __name__ == "__main__":
    main()
