"""Art check and clean-up for transparent PNGs. Reads {"inputs", "outdir"} on
stdin (docs/PLUGINS.md).

What a background cut leaves behind, and how each is found (colour rules
ported from rpgjs tools/studio/check-art.mjs and normalise.mjs):
- key colour: #FF00FF-like pixels still in the art (r, b > 200, g < 90);
- pink rim: magenta-blended pixels on the outline (normalise's isPinkRim);
- white fringe: light, low-saturation pixels on the outline, left by a white
  or checker background around complex shapes;
- holes: small transparent areas enclosed by the art (missing pixels cut into
  a texture); bigger enclosed areas are windows or gaps and are left alone;
- soft alpha: partly transparent pixels (game art should be hard-edged).

"Outline" means touching the transparent area outside the object (connected
to the canvas edge), so enclosed windows are not mistaken for an outline.
Fix mode writes a repaired copy; the source is never changed.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ART_ROOT = Path("/Applications/MAMP/htdocs/rpgjs/art")
MAX_FILES = 400
OVERLAY = {"key": (0, 255, 90), "rim": (255, 140, 0), "white": (0, 220, 255), "hole": (255, 230, 0), "soft": (90, 120, 255)}


def is_key(r, g, b):
    return (r > 200) & (b > 200) & (g < 90)


def is_pure_key(r, g, b):
    return (r > 215) & (b > 190) & (g < 40) & (np.abs(r - b) < 45)


def is_pink_rim(r, g, b):
    return (r > 90) & (b > 90) & (g < 0.6 * np.minimum(r, b)) & (np.abs(r - b) < 70)


def is_key_blend(r, g, b):
    """The key colour mixed into a dark outline: purple with no green at all (72, 0, 72)."""
    return (g < 0.35 * np.minimum(r, b)) & (np.abs(r - b) < 50) & (np.minimum(r, b) > 40)


def is_rim(r, g, b):
    return is_pink_rim(r, g, b) | is_key_blend(r, g, b)


def neighbour_mean(lum, inner):
    """Mean lightness of each pixel's 8 neighbours that are inside the art."""
    acc, cnt = np.zeros(lum.shape, np.float32), np.zeros(lum.shape, np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy or dx:
                s = np.roll(np.roll(inner, dy, 0), dx, 1)
                acc += np.roll(np.roll(lum, dy, 0), dx, 1) * s
                cnt += s
    return np.where(cnt > 0, acc / np.maximum(cnt, 1), 255)


def outside_of(solid):
    """Transparent pixels connected to the canvas edge."""
    labels, _ = ndimage.label(~solid)
    border = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    return np.isin(labels, border[border > 0])


def outline(solid, outside):
    """Solid pixels with a 4-neighbour in the outside area (the canvas edge counts as outside)."""
    pad = np.pad(outside, 1, constant_values=True)
    near = pad[:-2, 1:-1] | pad[2:, 1:-1] | pad[1:-1, :-2] | pad[1:-1, 2:]
    return solid & near


def peel(rgba, solid, test, depth, keep_shut, small=60):
    """Remove outline pixels passing `test`, layer by layer (up to `depth` layers).
    The outline faces any transparency except `keep_shut` (small holes, filled later)."""
    removed = np.zeros_like(solid)
    r, g, b = (rgba[..., c].astype(np.int32) for c in range(3))
    hit = test(r, g, b)
    for _ in range(depth):
        edge = outline(solid, ~solid & ~keep_shut) & hit
        if not edge.any():
            break
        solid = solid & ~edge
        removed |= edge
    # Streaks of rim colour that run into a seam touch the gap only at one end:
    # drop any small connected piece of it that touches transparency. Neon signs
    # are far bigger than `small` and stay.
    pieces, n = ndimage.label(solid & hit)
    if n:
        sizes = ndimage.sum(np.ones_like(pieces), pieces, range(1, n + 1))
        touching = set(np.unique(pieces[outline(solid, ~solid & ~keep_shut) & hit]).tolist()) - {0}
        drop = np.isin(pieces, [k for k in touching if sizes[k - 1] <= small])
        solid, removed = solid & ~drop, removed | drop
    return solid, removed


def peel_halo(rgba, solid, keep_shut, depth=2):
    """A light fringe left by a white, grey or checker background: outline pixels that
    are nearly grey and clearly lighter than the art just inside them."""
    rgb = rgba[..., :3].astype(np.float32)
    lum = rgb.mean(axis=2)
    neutral = (rgb.max(axis=2) - rgb.min(axis=2)) < 36
    removed = np.zeros_like(solid)
    for _ in range(depth):
        edge = outline(solid, ~solid & ~keep_shut)
        inner = solid & ~edge
        hit = edge & neutral & (lum > 90) & (lum > neighbour_mean(lum, inner) + 40)
        if not hit.any():
            break
        solid = solid & ~hit
        removed |= hit
    return solid, removed


def analyse(rgba, opts):
    """Every finding as a mask, plus the repaired picture."""
    alpha = rgba[..., 3]
    solid = alpha > 0
    r, g, b = (rgba[..., c].astype(np.int32) for c in range(3))
    outside = outside_of(solid)
    # Holes: enclosed transparent areas small enough to be damage, not design.
    labels, n = ndimage.label(~solid & ~outside)
    sizes = ndimage.sum(np.ones_like(labels), labels, range(1, n + 1)) if n else []
    small = [i + 1 for i, s in enumerate(sizes) if s <= opts["max_hole"]]
    holes = np.isin(labels, small) if small else np.zeros_like(solid)

    key = solid & is_key(r, g, b)
    # Clear: key colour that touches the outside (left from the cut), and pure
    # key anywhere unless enclosed key colour is kept on purpose.
    key_labels, _ = ndimage.label(key)
    touching = np.unique(key_labels[outline(solid, outside) & key])
    clear = np.isin(key_labels, touching[touching > 0])
    if opts["pockets"] == "clear":
        clear |= solid & is_pure_key(r, g, b)
    fixed_solid = solid & ~clear
    fixed_solid, rim = peel(rgba, fixed_solid, is_rim, 3, np.zeros_like(solid))
    white = np.zeros_like(solid)
    if opts["white"] == "edge":
        fixed_solid, white = peel_halo(rgba, fixed_solid, np.zeros_like(solid))
    soft = (alpha > 0) & (alpha < 255)

    out = rgba.copy()
    out[..., 3] = np.where(fixed_solid & (alpha >= 128), 255, 0)
    # Fill each small hole together with whatever rim was peeled round it, as long as
    # the area is still enclosed (peeling never opens a hole to the outside here).
    enclosed, _ = ndimage.label(~fixed_solid & ~outside_of(fixed_solid))
    grown = np.unique(enclosed[holes])
    out = fill_holes(out, np.isin(enclosed, grown[grown > 0]))
    # Only key colour that is cleared counts as a finding; the rest is neon.
    masks = {"key": clear, "rim": rim, "white": white, "hole": holes, "soft": soft}
    counts = {k: int(m.sum()) for k, m in masks.items()}
    counts["pink_inside"] = int((key & ~clear).sum())   # enclosed magenta-like pixels: usually neon, shown for judgement
    counts["holes"] = len(small)
    return masks, counts, out


def fill_holes(rgba, holes):
    """Fill hole pixels from their solid neighbours, from the hole's rim inward."""
    out = rgba.astype(np.float32)
    todo = holes.copy()
    for _ in range(64):
        if not todo.any():
            break
        solid = out[..., 3] > 0
        acc, cnt = np.zeros(out.shape[:2] + (3,), np.float32), np.zeros(out.shape[:2], np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == dx == 0:
                    continue
                s = np.roll(np.roll(solid, dy, 0), dx, 1)
                c = np.roll(np.roll(out[..., :3], dy, 0), dx, 1)
                acc += c * s[..., None]
                cnt += s
        ready = todo & (cnt > 0)
        out[ready, :3] = acc[ready] / cnt[ready, None]
        out[ready, 3] = 255
        todo &= ~ready
    return out.round().astype(np.uint8)


def on_checker(rgba, cell=8):
    """The picture over a dark checker, so transparency and fringes show."""
    h, w = rgba.shape[:2]
    yy, xx = np.indices((h, w))
    ground = np.where(((yy // cell + xx // cell) % 2)[..., None] == 0, 38, 52).astype(np.float32) * np.ones(3)
    a = rgba[..., 3:4].astype(np.float32) / 255
    return (rgba[..., :3] * a + ground * (1 - a)).astype(np.uint8)


def check_image(rgba, masks, fixed=None):
    """Findings drawn in their colours over the picture; the repaired copy beside it."""
    shown = on_checker(rgba)
    for name, m in masks.items():
        if name != "soft" and m.any():
            # A ring round each finding (dimmed picture inside it) so a single pixel shows at any size.
            ring = ndimage.binary_dilation(m, iterations=3) & ~ndimage.binary_dilation(m, iterations=1)
            shown[ring] = OVERLAY[name]
            shown[m] = OVERLAY[name]
    panels = [shown] + ([on_checker(fixed)] if fixed is not None else [])
    img = Image.fromarray(np.concatenate(panels, axis=1) if len(panels) > 1 else shown)
    k = max(1, min(4, 640 // max(1, rgba.shape[1])))
    return img.resize((img.width * k, img.height * k), Image.NEAREST)


def score(c):
    return c["key"] + c["rim"] + c["white"] + c["hole"] + c["soft"] // 10


def legend():
    return {"key colour": "green", "pink rim": "orange", "white fringe": "cyan", "holes": "yellow"}


def one(path, outdir, opts):
    rgba = np.array(Image.open(path).convert("RGBA"))
    masks, counts, fixed = analyse(rgba, opts)
    files = []
    check_image(rgba, masks, fixed if opts["mode"] == "fix" else None).save(outdir / "check.png")
    files.append("check.png")
    if opts["mode"] == "fix":
        Image.fromarray(fixed).save(outdir / "fixed.png")
        files.append("fixed.png")
    return files, {"file": str(path), "size": list(rgba.shape[1::-1]), "found": counts, "score": score(counts), "legend": legend()}


def scan(folder, outdir, opts):
    pngs = sorted(p for p in folder.rglob("*.png") if not any(part.startswith("_") for part in p.relative_to(folder).parts))
    if len(pngs) > MAX_FILES:
        raise SystemExit(f"{len(pngs)} PNGs in {folder}: pick a smaller folder (at most {MAX_FILES})")
    rows, sheets, files, pairs = [], [], [], []
    for p in pngs:
        rgba = np.array(Image.open(p).convert("RGBA"))
        masks, counts, fixed = analyse(rgba, opts)
        rel = str(p.relative_to(folder))
        rows.append({"file": rel, "size": list(rgba.shape[1::-1]), "found": counts, "score": score(counts)})
        if score(counts):
            sheets.append((score(counts), rel, check_image(rgba, masks, fixed if opts["mode"] == "fix" else None)))
        if opts["mode"] == "fix" and score(counts):
            dest = outdir / "fixed" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(fixed).save(dest)
            files.append(f"fixed/{rel}")
            pairs.append((score(counts), rel, rgba, fixed))
    rows.sort(key=lambda r: -r["score"])
    sheets.sort(key=lambda s: -s[0])
    if sheets:
        contact(sheets[:24]).save(outdir / "worst.png")
        files.insert(0, "worst.png")
    pairs.sort(key=lambda x: -x[0])
    for n in range(0, len(pairs), 5):   # before/after review pages, worst first
        name = f"before-after-{n // 5 + 1}.png"
        before_after(pairs[n:n + 5]).save(outdir / name)
        files.append(name)
    (outdir / "report.json").write_text(json.dumps(rows, indent=1))
    files.insert(0, "report.json")
    flagged = [r for r in rows if r["score"]]
    return files, {"folder": str(folder), "checked": len(rows), "flagged": len(flagged),
                   "worst": flagged[:15], "legend": legend()}


def busiest(changed, size=48):
    """Top-left corner of the size x size window holding the most changed pixels."""
    h, w = changed.shape
    if h <= size or w <= size:
        return 0, 0
    sums = changed.astype(np.int32).cumsum(0).cumsum(1)
    pad = np.pad(sums, ((1, 0), (1, 0)))
    win = pad[size:, size:] - pad[:-size, size:] - pad[size:, :-size] + pad[:-size, :-size]
    y, x = np.unravel_index(np.argmax(win), win.shape)
    return int(y), int(x)


def before_after(pairs, thumb=300, zoom=4, size=48):
    """One row per repaired file: before and after whole, then the busiest 48 px of
    changes at 4x, before and after, so single-pixel repairs can be judged."""
    big = size * zoom
    row_h = max(thumb, big) + 30
    sheet = Image.new("RGB", (2 * thumb + 2 * big + 50, row_h * len(pairs) + 10), (24, 24, 30))
    draw = ImageDraw.Draw(sheet)
    for n, (sc, rel, before, after) in enumerate(pairs):
        y = n * row_h + 8
        changed = np.any(before != after, axis=2)
        cy, cx = busiest(changed, size)
        draw.text((10, y), f"{rel}  score {sc}  {int(changed.sum())} px changed   before | after | close-up before | after",
                  fill=(230, 230, 230))
        x = 10
        for img in (before, after):
            whole = Image.fromarray(on_checker(img))
            whole.thumbnail((thumb, thumb), Image.NEAREST)
            sheet.paste(whole, (x, y + 18))
            x += thumb + 10
        for img in (before, after):
            crop = Image.fromarray(on_checker(img[cy:cy + size, cx:cx + size]))
            sheet.paste(crop.resize((crop.width * zoom, crop.height * zoom), Image.NEAREST), (x, y + 18))
            x += big + 10
    return sheet


def contact(items, width=1600, thumb=360, label=18):
    """The worst files' check images in a grid, each labelled with its path and score."""
    cols = max(1, width // (thumb + 16))
    cells = []
    for s, rel, img in items:
        img = img.copy()
        img.thumbnail((thumb, thumb), Image.NEAREST)
        cells.append((f"{rel}  ({s})", img))
    row_h = max(i.height for _, i in cells) + label + 16
    rows = (len(cells) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (thumb + 16), rows * row_h), (24, 24, 30))
    draw = ImageDraw.Draw(sheet)
    for n, (name, img) in enumerate(cells):
        x, y = (n % cols) * (thumb + 16) + 8, (n // cols) * row_h + 8
        draw.text((x, y), name[-52:], fill=(230, 230, 230))
        sheet.paste(img, (x, y + label))
    return sheet


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    opts = {"mode": i.get("mode", "check"), "white": i.get("white", "edge"),
            "max_hole": int(i.get("max_hole") or 24), "pockets": i.get("pockets", "clear")}
    if i.get("image"):
        files, data = one(Path(i["image"]), outdir, opts)
    elif (i.get("folder") or "").strip():
        raw = Path(i["folder"].strip()).expanduser()
        folder = (raw if raw.is_absolute() else ART_ROOT.parent / raw).resolve()
        if not folder.is_relative_to(ART_ROOT.resolve()) or not folder.is_dir():
            raise SystemExit(f"folder must be a directory under {ART_ROOT}")
        files, data = scan(folder, outdir, opts)
    else:
        raise SystemExit("give an image or a folder to scan")
    print(json.dumps({"files": files, "data": data}))


if __name__ == "__main__":
    main()
