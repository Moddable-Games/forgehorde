"""Comic lettering shapes for the Design editor's "balloon" layer: speech, whisper, thought,
shout, radio (a jagged electric edge, for speakers and intercoms) and caption boxes, with a
tail pointing at whoever speaks.

The outline is a list of closed SVG paths that overlap (body, bumps, spikes, tail). Each
renderer strokes every piece at twice the edge width, then fills every piece on top, so only
the outer edge shows and the joins disappear; no path union is needed. js/design/balloon.js
is the same code for the browser and must give the same numbers: same random numbers
(mulberry32), same order of calls.

Coordinates are the layer's own: (0, 0) is the box's top-left, w x h its size; the tail tip
[tx, ty] is in the same frame and may lie far outside the box.

Linked balloons (one speaker, several balloons in a row): "parts" is a list of
{text, x, y, w, h} in the same frame, each drawn as another lobe of the same shape joined to
the one before by a neck, all in one outline, so the chain reads as one shape with no edge
between its lobes. The tail leaves the first lobe (the layer's own box).
"""
import math
import re

SHAPES = ("speech", "whisper", "thought", "shout", "radio", "caption")
K = 0.5522847498   # cubic Bezier handle length for a quarter ellipse

# The share of the box (width, height) the words may use, by shape; captions use padding.
INNER = {"speech": 0.74, "whisper": 0.74, "thought": 0.62, "shout": 0.6, "radio": 0.7}


def rng(seed):
    """mulberry32: the same sequence as js/design/balloon.js."""
    state = [int(seed) & 0xFFFFFFFF]

    def nxt():
        state[0] = (state[0] + 0x6D2B79F5) & 0xFFFFFFFF
        t = state[0]
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296
    return nxt


def f(v):
    """Two decimals, a tie rounded away from zero, done by hand so js/design/balloon.js gives the
    same text (Python's format rounds a tie to even, JavaScript's toFixed rounds it up)."""
    n = math.floor(abs(v) * 100 + 0.5)
    return f"{'-' if v < 0 and n else ''}{n // 100}.{n % 100:02d}"


def ellipse(cx, cy, rx, ry):
    kx, ky = rx * K, ry * K
    return (f"M{f(cx + rx)} {f(cy)}"
            f"C{f(cx + rx)} {f(cy + ky)} {f(cx + kx)} {f(cy + ry)} {f(cx)} {f(cy + ry)}"
            f"C{f(cx - kx)} {f(cy + ry)} {f(cx - rx)} {f(cy + ky)} {f(cx - rx)} {f(cy)}"
            f"C{f(cx - rx)} {f(cy - ky)} {f(cx - kx)} {f(cy - ry)} {f(cx)} {f(cy - ry)}"
            f"C{f(cx + kx)} {f(cy - ry)} {f(cx + rx)} {f(cy - ky)} {f(cx + rx)} {f(cy)}Z")


def polygon(points):
    return "M" + "L".join(f"{f(x)} {f(y)}" for x, y in points) + "Z"


def _perimeter(rx, ry):
    return math.pi * (3 * (rx + ry) - math.sqrt((3 * rx + ry) * (rx + 3 * ry)))


MAX_PARTS = 6
TOKEN = re.compile(r"[MCLQZ]|-?[0-9]+(?:\.[0-9]+)?")


def shift(d, dx, dy):
    """An outline path moved by (dx, dy): every command is absolute and takes x, y pairs."""
    out, nums, last_num = [], 0, False
    for tok in TOKEN.findall(d):
        if tok.isalpha():
            out.append(tok)
            last_num = False
            continue
        v = float(tok) + (dx if nums % 2 == 0 else dy)
        nums += 1
        out.append((" " if last_num else "") + f(v))
        last_num = True
    return "".join(out)


def part_layer(layer, i):
    """Part i of a linked balloon as a balloon of its own (no tail, no parts), at (0, 0)."""
    p = layer["parts"][i]
    return {**layer, "text": p.get("text", ""), "w": float(p.get("w", 1)), "h": float(p.get("h", 1)), "tail": None,
            "parts": None, "seed": int(layer.get("seed", 1)) + 7919 * (i + 1)}


def _neck(a, b, width):
    """A band from centre a to centre b, `width` across."""
    (ax, ay), (bx, by) = a, b
    length = math.hypot(bx - ax, by - ay) or 1.0
    nx, ny = -(by - ay) / length * width / 2, (bx - ax) / length * width / 2
    return polygon([(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)])


def outline(layer):
    """The balloon's pieces as SVG path strings, in drawing order: its own lobe, then each
    linked part's lobe with a neck to the lobe before it."""
    parts = (layer.get("parts") or [])[:MAX_PARTS]
    w, h = max(float(layer.get("w", 0)), 1.0), max(float(layer.get("h", 0)), 1.0)
    if layer.get("shape") == "caption" and parts:
        return _caption_chain(w, h, parts)
    pieces = _lobe(layer)
    before = ((w / 2, h / 2), min(w, h))
    for i, p in enumerate(parts):
        sub = part_layer(layer, i)
        px, py, pw, ph = float(p.get("x", 0)), float(p.get("y", 0)), max(sub["w"], 1.0), max(sub["h"], 1.0)
        centre = (px + pw / 2, py + ph / 2)
        if layer.get("shape") != "caption":
            pieces.append(_neck(before[0], centre, min(before[1], min(pw, ph)) * 0.3))
        pieces += [shift(d, px, py) for d in _lobe(sub)]
        before = (centre, min(pw, ph))
    return pieces


def _caption_chain(w, h, parts):
    """Linked caption boxes: boxes stacked edge to edge with the same left side and width
    become one rectangle (two overlapping corners would show a nick); others stay their own."""
    rects = [[0.0, 0.0, w, h]]
    for p in parts:
        x, y, pw, ph = float(p.get("x", 0)), float(p.get("y", 0)), max(float(p.get("w", 1)), 1.0), max(float(p.get("h", 1)), 1.0)
        r = rects[-1]
        if abs(x - r[0]) < 0.01 and abs(pw - r[2]) < 0.01 and r[1] <= y <= r[1] + r[3] + 0.01:
            r[3] = max(r[3], y + ph - r[1])
        else:
            rects.append([x, y, pw, ph])
    return [polygon([(x, y), (x + rw, y), (x + rw, y + rh), (x, y + rh)]) for x, y, rw, rh in rects]


def _lobe(layer):
    """One lobe's pieces (body, bumps or spikes, tail)."""
    w, h = max(float(layer.get("w", 0)), 1.0), max(float(layer.get("h", 0)), 1.0)
    shape = layer.get("shape", "speech")
    r = rng(layer.get("seed", 1))
    cx, cy, rx, ry = w / 2, h / 2, w / 2, h / 2
    side = min(w, h)
    pieces = []
    tail = layer.get("tail")

    if shape == "caption":
        return [polygon([(0, 0), (w, 0), (w, h), (0, h)])]

    if shape == "thought":
        pieces.append(ellipse(cx, cy, rx * 0.86, ry * 0.86))
        n = max(8, round(_perimeter(rx, ry) / (side * 0.34)))
        for i in range(n):
            a = 2 * math.pi * i / n + (r() - 0.5) * 0.25
            br = _perimeter(rx, ry) / n * (0.6 + r() * 0.15)
            pieces.append(ellipse(cx + rx * 0.82 * math.cos(a), cy + ry * 0.82 * math.sin(a), br, br))
        if tail:
            tx, ty = float(tail[0]), float(tail[1])
            a = math.atan2((ty - cy) / ry, (tx - cx) / rx)
            ex, ey = cx + rx * math.cos(a), cy + ry * math.sin(a)
            if math.hypot(tx - cx, ty - cy) > math.hypot(ex - cx, ey - cy):
                for t, s in ((0.3, 0.09), (0.62, 0.065), (0.9, 0.045)):
                    pieces.append(ellipse(ex + (tx - ex) * t, ey + (ty - ey) * t, side * s, side * s))
        return pieces

    if shape in ("shout", "radio"):
        n = max(10, round(_perimeter(rx, ry) / (side * (0.2 if shape == "shout" else 0.09))))
        points = []
        for i in range(2 * n):
            a = math.pi * i / n
            if shape == "shout":
                a += (r() - 0.5) * (math.pi / n) * 0.6
                k = (0.98 + r() * 0.12) if i % 2 == 0 else 0.8
            else:
                k = 1.0 if i % 2 == 0 else 0.9
            points.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
        pieces.append(polygon(points))
    else:   # speech, whisper
        pieces.append(ellipse(cx, cy, rx, ry))

    if tail:
        tx, ty = float(tail[0]), float(tail[1])
        a = math.atan2((ty - cy) / ry, (tx - cx) / rx)
        ex, ey = cx + rx * math.cos(a), cy + ry * math.sin(a)
        if math.hypot(tx - cx, ty - cy) > math.hypot(ex - cx, ey - cy) + 2:
            spread = 0.22
            b1 = (cx + rx * 0.75 * math.cos(a - spread), cy + ry * 0.75 * math.sin(a - spread))
            b2 = (cx + rx * 0.75 * math.cos(a + spread), cy + ry * 0.75 * math.sin(a + spread))
            bend = float(layer.get("tail_bend", 0.15))   # curve sideways by this share of the tail's length
            mx, my = (b1[0] + b2[0]) / 2, (b1[1] + b2[1]) / 2
            length = math.hypot(tx - mx, ty - my)
            nx, ny = -(ty - my) / length, (tx - mx) / length
            c1 = (b1[0] + (tx - b1[0]) * 0.55 + nx * length * bend, b1[1] + (ty - b1[1]) * 0.55 + ny * length * bend)
            c2 = (b2[0] + (tx - b2[0]) * 0.55 + nx * length * bend, b2[1] + (ty - b2[1]) * 0.55 + ny * length * bend)
            pieces.append(f"M{f(b1[0])} {f(b1[1])}Q{f(c1[0])} {f(c1[1])} {f(tx)} {f(ty)}"
                          f"Q{f(c2[0])} {f(c2[1])} {f(b2[0])} {f(b2[1])}Z")
    return pieces


def inner(layer):
    """(x, y, w, h) of the area the words may use."""
    w, h = float(layer.get("w", 0)), float(layer.get("h", 0))
    shape = layer.get("shape", "speech")
    if shape == "caption":
        pad = float(layer.get("size", 12)) * 0.4 + float(layer.get("edge_width", 1.5))
        return pad, pad, max(w - 2 * pad, 1), max(h - 2 * pad, 1)
    k = INNER.get(shape, 0.74)
    return w * (1 - k) / 2, h * (1 - k) / 2, w * k, h * k


def words(layer):
    """The text layer drawn inside the balloon: centred, vertically centred in the inner area."""
    ix, iy, iw, ih = inner(layer)
    t = {"type": "text", "text": layer.get("text", ""), "font": layer.get("font"), "size": layer.get("size", 12),
         "line": layer.get("line", 1.15), "spacing": layer.get("spacing", 0), "fill": layer.get("ink", "#111111"),
         "align": layer.get("align", "centre"), "x": ix, "y": iy, "w": iw, "h": ih}
    return t


def all_words(layer):
    """The text layers of the balloon and of each linked part, in the balloon's frame."""
    out = [words(layer)]
    for i, p in enumerate((layer.get("parts") or [])[:MAX_PARTS]):
        t = words(part_layer(layer, i))
        out.append({**t, "x": t["x"] + float(p.get("x", 0)), "y": t["y"] + float(p.get("y", 0))})
    return out


def parts_fit(layer, text_lines):
    """For each linked part, whether its words fit: [(fits, lines used, lines with room)]."""
    return [fits(part_layer(layer, i), text_lines) for i in range(len((layer.get("parts") or [])[:MAX_PARTS]))]


def fits(layer, text_lines):
    """(fits, lines used, lines with room) for the words in the inner area. text_lines is
    design_render.text_lines (passed in to keep this module free of Skia)."""
    t = words(layer)
    lines, lh = text_lines(t)
    room = max(int((t["h"] + 0.01) // lh), 0)
    too_wide = any(width > t["w"] + 0.5 for _, _, width in lines)
    return (len(lines) <= room and not too_wide), len(lines), room


def fit_size(layer, text_lines, aspect=None):
    """The smallest balloon (w, h) of the given aspect (default the layer's) whose inner
    area holds the words: the size the words need, for building pages from a script."""
    w0, h0 = float(layer.get("w", 100)) or 100, float(layer.get("h", 60)) or 60
    aspect = aspect or w0 / h0
    lo, hi = 10.0, 4000.0
    for _ in range(30):
        mid = (lo + hi) / 2
        probe = {**layer, "w": mid, "h": mid / aspect}
        if fits(probe, text_lines)[0]:
            hi = mid
        else:
            lo = mid
    return hi, hi / aspect
