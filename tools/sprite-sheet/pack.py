"""Frames into a sprite sheet: a board split into its frames, frames aligned on
their feet, packed one action per row, with a manifest and preview GIFs.
Model-free and the same for every source, so frames from the baseline, another
local model or a hand-drawn board all come out in one comparable format.
"""
import json

import numpy as np
from PIL import Image
from scipy import ndimage

BACKDROP = (38, 40, 51)   # preview ground: dark, so neon and pale outlines both read


def split_board(rgba, mask):
    """The separate figures on a board, in reading order (rows top to bottom, then left to right).
    Each large connected part is a figure; small loose bits (a raised weapon, a spark, a
    detached foot) join the nearest figure when close to it, else are dropped. Large parts
    never merge, so frames drawn close together stay apart (a dilation joined a whole
    walk row into one figure, 2026-11-16)."""
    labels, n = ndimage.label(mask)
    if not n:
        raise SystemExit("no frames found on the board")
    sizes = ndimage.sum(mask, labels, range(1, n + 1))
    slices = ndimage.find_objects(labels)
    big = [i for i in range(n) if sizes[i] >= 0.15 * sizes.max()]
    reach = 0.15 * np.median([slices[i][0].stop - slices[i][0].start for i in big])
    owner = {i: i for i in big}
    for i in range(n):
        if i in owner:
            continue
        ys, xs = slices[i]
        gaps = [max(0, slices[b][0].start - ys.stop, ys.start - slices[b][0].stop)
                + max(0, slices[b][1].start - xs.stop, xs.start - slices[b][1].stop) for b in big]
        if min(gaps) <= reach:
            owner[i] = big[int(np.argmin(gaps))]
    narrowest = min(slices[b][1].stop - slices[b][1].start for b in big)
    boxes = []
    for b in big:
        part = np.isin(labels, [i + 1 for i, o in owner.items() if o == b])
        ys, xs = np.nonzero(part)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        for c0, c1 in split_wide(part[y0:y1, x0:x1], narrowest):
            piece = part[y0:y1, x0 + c0:x0 + c1]
            rows = np.flatnonzero(piece.any(1))
            frame = rgba[y0 + rows[0]:y0 + rows[-1] + 1, x0 + c0:x0 + c1].copy()
            frame[..., 3] = np.where(piece[rows[0]:rows[-1] + 1], 255, 0)
            boxes.append((y0 + rows[0], y0 + rows[-1] + 1, x0 + c0, frame))
    tall = np.median([b[1] - b[0] for b in boxes])
    rows = []
    for b in sorted(boxes, key=lambda b: (b[0] + b[1]) / 2):
        mid = (b[0] + b[1]) / 2
        if rows and abs(mid - rows[-1][0]) < tall / 2:
            rows[-1][1].append(b)
        else:
            rows.append([mid, [b]])
    return [b[3] for _, row in rows for b in sorted(row, key=lambda b: b[2])]


def split_wide(part, single):
    """Column ranges of the figures in one connected piece. Figures drawn touching (cloaks
    overlapping in a walk cycle, 2026-11-16) join into one piece. `single` is the width of
    the narrowest piece on the board: a piece at least 1.6 times that and wider than 0.75 of
    its own height is cut into round(width / single) figures, each cut at the thinnest
    column near where an even split falls. (A front view beside side views is about 1.5
    times as wide and stays whole.)"""
    h, w = part.shape
    k = round(w / single) if w >= 1.6 * single and w / h > 0.75 else 1
    if k <= 1:
        return [(0, w)]
    columns = part.sum(0)
    cuts = [0]
    for j in range(1, k):
        lo, hi = int(w * (j - 0.3) / k), int(w * (j + 0.3) / k)
        cuts.append(lo + int(np.argmin(columns[lo:hi])))
    cuts.append(w)
    return list(zip(cuts[:-1], cuts[1:]))


def align(frames, margin=2):
    """Each frame on one cell size: feet on the bottom row less the margin, centred on the
    middle of its solid pixels (steadier than the box centre when an arm or weapon sticks out)."""
    boxes = []
    for f in frames:
        ys, xs = np.nonzero(f[..., 3])
        boxes.append((ys.min(), ys.max(), xs.min(), xs.max(), xs.mean()))
    height = max(b[1] - b[0] + 1 for b in boxes) + 2 * margin
    half = max(max(b[4] - b[2], b[3] - b[4]) for b in boxes)
    width = int(2 * np.ceil(half) + 1 + 2 * margin)
    out = []
    for f, (y0, y1, x0, x1, cx) in zip(frames, boxes):
        cell = np.zeros((height, width, 4), np.uint8)
        top = height - margin - (y1 - y0 + 1)
        left = int(round(width / 2 - (cx - x0)))
        piece = f[y0:y1 + 1, x0:x1 + 1]
        cl, cr = max(0, -left), max(0, left + piece.shape[1] - width)
        cell[top:top + piece.shape[0], left + cl:left + piece.shape[1] - cr] = piece[:, cl:piece.shape[1] - cr]
        out.append(cell)
    return out


def sheet(actions):
    """One row per action, frames left to right; every cell the same size."""
    ch, cw = next(iter(actions.values()))[0].shape[:2]
    cols = max(len(f) for f in actions.values())
    out = np.zeros((ch * len(actions), cw * cols, 4), np.uint8)
    for r, frames in enumerate(actions.values()):
        for c, f in enumerate(frames):
            out[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw] = f
    return out


def zoom_for(cell_h, target=320):
    """Whole-number enlargement so a preview is about target px tall (pixels stay square)."""
    return max(1, round(target / cell_h))


def on_backdrop(frame, zoom):
    img = Image.new("RGB", (frame.shape[1], frame.shape[0]), BACKDROP)
    img.paste(Image.fromarray(frame), (0, 0), Image.fromarray(frame))
    return img.resize((img.width * zoom, img.height * zoom), Image.NEAREST)


def gif(path, frames, fps, zoom):
    pics = [on_backdrop(f, zoom) for f in frames]
    pics[0].save(path, save_all=True, append_images=pics[1:], duration=round(1000 / fps), loop=0, disposal=2)


def preview(path, actions, fps, zoom):
    """Every action side by side, played together (each loops on its own length)."""
    count = max(len(f) for f in actions.values())
    pics = []
    for k in range(count):
        row = [on_backdrop(frames[k % len(frames)], zoom) for frames in actions.values()]
        pic = Image.new("RGB", (sum(p.width for p in row) + 8 * zoom * (len(row) - 1), row[0].height), BACKDROP)
        x = 0
        for p in row:
            pic.paste(p, (x, 0))
            x += p.width + 8 * zoom
        pics.append(pic)
    pics[0].save(path, save_all=True, append_images=pics[1:], duration=round(1000 / fps), loop=0, disposal=2)


def manifest(actions, fps, palette, extra):
    ch, cw = next(iter(actions.values()))[0].shape[:2]
    return {
        "cell": {"width": cw, "height": ch},
        "pivot": {"x": cw // 2, "y": ch - 1, "note": "feet on this row, centred"},
        "actions": {name: {"row": r, "frames": len(f), "fps": fps[name], "loop": name != "hurt"}
                    for r, (name, f) in enumerate(actions.items())},
        "palette": ["#%02x%02x%02x" % tuple(int(v) for v in c) for c in palette],
        **extra,
    }


def write(outdir, actions, fps, palette, extra):
    """sheet.png (true size), preview.gif, one GIF per action and manifest.json; returns the file names."""
    Image.fromarray(sheet(actions)).save(outdir / "sheet.png")
    zoom = zoom_for(next(iter(actions.values()))[0].shape[0])
    preview(outdir / "preview.gif", actions, max(fps.values()) if len(actions) == 1 else 8, zoom)
    files = ["preview.gif", "sheet.png"]
    for name, frames in actions.items():
        gif(outdir / f"{name}.gif", frames, fps[name], zoom)
        files.append(f"{name}.gif")
    (outdir / "manifest.json").write_text(json.dumps(manifest(actions, fps, palette, extra), indent=1))
    return files + ["manifest.json"], zoom
