"""WaveFunctionCollapse district layouts, checked for walkability.
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

Our own small version of the overlapping model from mxgmn/WaveFunctionCollapse
(MIT; the idea, not its code): every N x N window of an example char-grid
layout is a pattern, weighted by how often it appears; the output is a grid of
patterns where every pair of neighbours overlaps consistently. Each cell is
collapsed in turn (the one with the fewest options left, ties broken by a
little noise), and the choice is propagated to the neighbours until nothing
changes. A contradiction (a cell with no pattern left) starts the attempt again
with the next seed.

Then the walkability check (roadmap 5): every char not in the example's
"blocked" list is walkable; cells are joined 4-way, except across a change of
level (raised plazas only reached where the example reaches them). Reported:
the share of walkable ground in the largest connected area, the pockets cut off
from it, which map edges the main area reaches (a city map must join its
neighbours), and how far the share of open ground strays from the example's
(4 x 4 patterns can drift into one huge plaza or nothing but lots). Layouts are
ranked by that check. First run (2026-11-16, District 42 preview, 4 x 4,
mirror): 634 patterns, about 3-5 s a layout, two of three fully joined.
"""
import json
import sys
import time
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
DIRS = [(-1, 0), (0, 1), (1, 0), (0, -1)]   # up, right, down, left
OPPOSITE = [2, 3, 0, 1]


def say(line):
    print(line, file=sys.stderr, flush=True)


def variants(block, symmetry):
    """The pattern and, by symmetry setting, its mirror and rotations."""
    out = [block]
    if symmetry in ("mirror", "all"):
        out.append(np.fliplr(block))
    if symmetry == "all":
        for k in (1, 2, 3):
            r = np.rot90(block, k)
            out += [r, np.fliplr(r)]
    return out


def learn(grid, n, symmetry):
    """Patterns (as tuples), their weights, and which may sit beside which in each direction."""
    h, w = grid.shape
    counts = {}
    for y in range(h - n + 1):
        for x in range(w - n + 1):
            for v in variants(grid[y:y + n, x:x + n], symmetry):
                key = v.tobytes()
                if key not in counts:
                    counts[key] = [v.copy(), 0]
                counts[key][1] += 1
    patterns = [v for v, _ in counts.values()]
    weights = np.array([c for _, c in counts.values()], dtype=float)
    p = len(patterns)
    stack = np.stack(patterns)   # (P, n, n)
    compat = np.zeros((4, p, p), dtype=bool)
    for d, (dy, dx) in enumerate(DIRS):
        # pattern b may sit at offset (dy, dx) from a if their overlap agrees
        ay0, ay1 = max(0, dy), n + min(0, dy)
        ax0, ax1 = max(0, dx), n + min(0, dx)
        a_part = stack[:, ay0:ay1, ax0:ax1].reshape(p, -1)
        b_part = stack[:, ay0 - dy:ay1 - dy, ax0 - dx:ax1 - dx].reshape(p, -1)
        compat[d] = (a_part[:, None, :] == b_part[None, :, :]).all(axis=2)
    return stack, weights, compat


def collapse(stack, weights, compat, out_h, out_w, rng):
    """One attempt. Returns the char grid, or None on a contradiction."""
    n = stack.shape[1]
    p = len(weights)
    wh, ww = out_h - n + 1, out_w - n + 1
    wave = np.ones((wh, ww, p), dtype=bool)
    logw = np.log(weights)
    compat_f = compat.astype(np.float32)

    def propagate(start):
        todo = deque(start)
        while todo:
            y, x = todo.popleft()
            here = wave[y, x].astype(np.float32)
            for d, (dy, dx) in enumerate(DIRS):
                ny, nx = y + dy, x + dx
                if not (0 <= ny < wh and 0 <= nx < ww):
                    continue
                allowed = (here @ compat_f[d]) > 0
                cell = wave[ny, nx]
                new = cell & allowed
                if not new.any():
                    return False
                if (new != cell).any():
                    wave[ny, nx] = new
                    todo.append((ny, nx))
        return True

    while True:
        options = wave.sum(axis=2)
        if (options == 0).any():
            return None
        if (options == 1).all():
            break
        # entropy of the weighted options left in each undecided cell
        wsum = (wave * weights).sum(axis=2)
        wlog = (wave * weights * logw).sum(axis=2)
        entropy = np.log(wsum) - wlog / wsum
        entropy[options == 1] = np.inf
        entropy += rng.random(entropy.shape) * 1e-6
        y, x = np.unravel_index(np.argmin(entropy), entropy.shape)
        live = np.flatnonzero(wave[y, x])
        pick = rng.choice(live, p=weights[live] / weights[live].sum())
        wave[y, x] = False
        wave[y, x, pick] = True
        if not propagate([(y, x)]):
            return None
    chosen = wave.argmax(axis=2)
    out = np.empty((out_h, out_w), dtype=stack.dtype)
    for y in range(out_h):
        for x in range(out_w):
            wy, wx = min(y, wh - 1), min(x, ww - 1)
            out[y, x] = stack[chosen[wy, wx], y - wy, x - wx]
    return out


def walkability(rows, blocked, levels):
    """Largest 4-connected walkable area (no step across a level change) and what it reaches."""
    h, w = len(rows), len(rows[0])
    walk = [[rows[y][x] not in blocked for x in range(w)] for y in range(h)]
    level = [[levels.get(rows[y][x], 0) for x in range(w)] for y in range(h)]
    label = [[-1] * w for _ in range(h)]
    areas = []
    for sy in range(h):
        for sx in range(w):
            if not walk[sy][sx] or label[sy][sx] >= 0:
                continue
            idx, size, todo = len(areas), 0, deque([(sy, sx)])
            label[sy][sx] = idx
            while todo:
                y, x = todo.popleft()
                size += 1
                for dy, dx in DIRS:
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < h and 0 <= nx < w and walk[ny][nx] and label[ny][nx] < 0 \
                            and level[ny][nx] == level[y][x]:
                        label[ny][nx] = idx
                        todo.append((ny, nx))
            areas.append(size)
    total = sum(areas)
    if not areas:
        return {"walkable_share": 0, "main_share": 0, "pockets": 0, "edges": []}, label, -1
    main = max(range(len(areas)), key=areas.__getitem__)
    edges = [name for name, cells in (
        ("north", [(0, x) for x in range(w)]), ("south", [(h - 1, x) for x in range(w)]),
        ("west", [(y, 0) for y in range(h)]), ("east", [(y, w - 1) for y in range(h)]))
        if any(label[y][x] == main for y, x in cells)]
    pockets = sorted((s for i, s in enumerate(areas) if i != main), reverse=True)
    return {"walkable_share": round(total / (h * w), 3), "main_share": round(areas[main] / total, 3),
            "pockets": len(pockets), "pocket_cells": sum(pockets), "edges": edges}, label, main


def render(rows, colours, label, main, path, cell=10):
    h, w = len(rows), len(rows[0])
    im = Image.new("RGB", (w * cell, h * cell))
    dr = ImageDraw.Draw(im)
    for y in range(h):
        for x in range(w):
            box = [x * cell, y * cell, (x + 1) * cell - 1, (y + 1) * cell - 1]
            if label[y][x] < 0:   # blocked (building lots): near black with a hatch, so the walkable shape reads
                dr.rectangle(box, fill="#0d0e12")
                dr.line([box[0], box[3], box[2], box[1]], fill="#24262e")
                continue
            c = colours.get(rows[y][x], "#808080")
            if label[y][x] != main:   # walkable but cut off from the main area
                c = "#d23a3a"
            dr.rectangle(box, fill=c)
    im.save(path)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    example = json.loads((HERE / "examples" / f"{inputs.get('example', 'district-preview')}.json").read_text())
    n = int(inputs.get("pattern", 3))
    size = int(inputs.get("size", 50))
    symmetry = inputs.get("symmetry", "mirror")
    seed, count = int(inputs.get("seed", 1)), int(inputs.get("count", 4))
    grid = np.array([list(r) for r in example["rows"]], dtype="<U1")
    started = time.time()
    stack, weights, compat = learn(grid, n, symmetry)
    say(f"{example['name']}: {len(weights)} patterns of {n} x {n} ({symmetry} symmetry) in {time.time() - started:.1f} s")
    blocked, levels = set(example["blocked"]), example.get("levels", {})
    ex_check, ex_label, ex_main = walkability(example["rows"], blocked, levels)
    render(example["rows"], example["colours"], ex_label, ex_main, outdir / "example.png")
    layouts, tries, s = [], 0, seed
    while len(layouts) < count and tries < count * 20:
        tries += 1
        rng = np.random.default_rng(s)
        t0 = time.time()
        out = collapse(stack, weights, compat, size, size, rng)
        if out is None:
            say(f"seed {s}: contradiction, next seed")
            s += 1
            continue
        rows = ["".join(r) for r in out]
        check, label, main_area = walkability(rows, blocked, levels)
        name = f"layout-{s}.png"
        render(rows, example["colours"], label, main_area, outdir / name)
        say(f"seed {s}: {time.time() - t0:.1f} s, main area {check['main_share']:.0%} of walkable ground, "
            f"{check['pockets']} pocket(s), edges {'/'.join(check['edges']) or 'none'}")
        # how far the mix of open ground and building lots strays from the example's
        check["mix_gap"] = round(abs(check["walkable_share"] - ex_check["walkable_share"]), 3)
        layouts.append({"file": name, "seed": s, "rows": rows, **check})
        s += 1
    # best first: all four edges reached, then most ground joined, then closest to the example's mix
    layouts.sort(key=lambda l: (-len(l["edges"]), -round(l["main_share"], 1), l["mix_gap"], l["pockets"]))
    (outdir / "layouts.json").write_text(json.dumps({"example": example["name"], "pattern": n, "symmetry": symmetry,
                                                     "layouts": layouts}, indent=1))
    print(json.dumps({"files": ["example.png"] + [l["file"] for l in layouts] + ["layouts.json"], "data": {
        "model": "WaveFunctionCollapse (overlapping)", "example": example["name"], "patterns": len(weights),
        "attempts": tries, "example_check": ex_check,
        "layouts": [{k: l[k] for k in ("file", "seed", "main_share", "pockets", "pocket_cells", "edges", "walkable_share", "mix_gap")}
                    for l in layouts]}}))


main()
