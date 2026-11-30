"""A comic issue as a Design: pages laid out from the script, an empty panel per script panel
(carrying its description, notes and style), and every line lettered in its kind of box.

Input (the shape tools like rpgjs's plan-issue.py write):
    {"title", "style": {look, strength, spot, model} or null,
     "cover": {"description"} or null,
     "pages": [{"number", "title", "panels": [{"id": "2.3", "notes": "wide", "description",
                "style": {...} or null, "draw": {"tags"} optional,
                "lines": [{"kind": "speech|caption|neon|intercom|sfx", "who", "text"}]}]}]}

Layout: a panel marked wide (or establishing, splash) gets a row to itself; the others pair
up, two to a row, in reading order. Lettering is placed in reading order down each panel:
captions in the top-left corner, balloons alternating sides as the speaker changes, their
tails pointing down into the picture (drag the tips onto the speakers once the pictures are
in), sound effects large across the lower half. Each box is sized to its words; when a
panel's lettering would cover more than about half of it, the words are made smaller and the
panel is listed in "notes".
"""
import random
import uuid

from . import design_balloon as B
from . import design_render as R

PAGE = (477.0, 738.0)          # a US comic page in points (6.625 x 10.25 in)
FONT, SFX_FONT = "ComicNeue-Bold", "Bangers-Regular"
LOOK = {   # lettering by line kind
    "speech": {"shape": "speech", "bg": "#ffffff", "ink": "#111111", "edge": "#111111"},
    "caption": {"shape": "caption", "bg": "#ffe98a", "ink": "#111111", "edge": "#111111"},
    "neon": {"shape": "caption", "bg": "#0b1020", "ink": "#e6fbff", "edge": "#28e0ff"},
    "intercom": {"shape": "radio", "bg": "#e8f4ff", "ink": "#0d2a4a", "edge": "#0d2a4a"},
}
WIDE = ("wide", "establishing", "splash")


def _id():
    return uuid.uuid4().hex[:10]


def _base(kind, name, **kw):
    return {"id": _id(), "type": kind, "name": name, "hidden": False, "locked": False, "rotate": 0, "opacity": 1,
            "blend": "normal", "effects": [], **kw}


def rows_for(panels):
    """Panels grouped into rows: wide ones alone, the rest in pairs, in reading order."""
    rows, waiting = [], []
    for p in panels:
        if any(w in (p.get("notes") or "").lower() for w in WIDE):
            if waiting:
                rows.append(waiting)
                waiting = []
            rows.append([p])
        else:
            waiting.append(p)
            if len(waiting) == 2:
                rows.append(waiting)
                waiting = []
    if waiting:
        rows.append(waiting)
    return rows


def panel_boxes(rows, W, H):
    side = min(W, H)
    m, g = round(side * 0.05), round(side * 0.022)
    shares = [1.2 if len(r) == 1 else 1.0 for r in rows]
    usable_h = H - 2 * m - g * (len(rows) - 1)
    out, y = [], m
    for row, share in zip(rows, shares):
        h = usable_h * share / sum(shares)
        usable_w = W - 2 * m - g * (len(row) - 1)
        x = m
        for p in row:
            w = usable_w / len(row)
            out.append((p, (x, y, w, h)))
            x += w + g
        y += h + g
    return out, max(2, round(side / 160))


def _fit_caption(layer, width):
    """A caption box of the given width, as tall as its words need."""
    layer = {**layer, "w": width, "h": 10}
    lo, hi = 4.0, 2000.0
    for _ in range(25):
        mid = (lo + hi) / 2
        if B.fits({**layer, "h": mid}, R.text_lines)[0]:
            hi = mid
        else:
            lo = mid
    return {**layer, "h": round(hi + 0.5, 1)}


def letter_panel(panel, box, size, caps):
    """The lettering layers for one panel, and whether the words had to shrink."""
    x, y, w, h = box
    inset = max(3.0, w * 0.03)
    for attempt in range(6):
        out, cy, side, last, prev_kind, prev_who = [], y + inset, 0, None, None, None
        sz = size * (0.9 ** attempt)
        for line in panel.get("lines") or []:
            text = line["text"].upper() if caps and line["kind"] != "sfx" else line["text"]
            if line["kind"] == "sfx":
                fs = min(w / max(len(text), 3) * 1.5, h * 0.35)
                out.append(_base("text", f"{panel['id']} SFX", text=text, font=SFX_FONT, size=round(fs, 1), align="centre",
                                 x=x + w * 0.1, y=min(y + h * 0.58, y + h - inset - fs * 1.35), w=w * 0.8, h=fs * 1.2, rotate=random.Random(text).uniform(-10, 10),
                                 fill={"type": "linear", "angle": 90, "stops": [[0, "#fff36b"], [1, "#ff3d2e"]]},
                                 stroke="#111111", stroke_width=round(max(1.0, fs / 16), 2)))
                continue
            prev = out[-1] if out and out[-1]["type"] == "balloon" else None
            if (prev and line["kind"] in ("speech", "intercom", "neon", "caption")
                    and line["kind"] == prev_kind and line.get("who") == prev_who and len(prev.get("parts") or []) < B.MAX_PARTS):
                # the same speaker again: a linked part of the balloon before, one shape
                part = {"text": text, "x": 0, "y": 0, "w": 1, "h": 1}
                probe = {**prev, "text": text, "parts": None, "tail": None}
                if prev["shape"] == "caption":
                    probe = _fit_caption(probe, prev["w"])
                    pw, ph = probe["w"], probe["h"]
                else:
                    aspect = 1.5 if len(text) < 18 else 1.9 if len(text) < 50 else 2.2
                    pw, ph = B.fit_size({**probe, "w": aspect, "h": 1}, R.text_lines)
                    pw, ph = round(pw + 1, 1), round(ph + 1, 1)
                lobes = [(0.0, 0.0, prev["w"], prev["h"])] + [(q["x"], q["y"], q["w"], q["h"]) for q in prev.get("parts") or []]
                lx, ly, lw, lh = lobes[-1]
                right = prev["x"] + lx + lw / 2 < x + w / 2   # step towards the panel's middle
                px = lx + lw * 0.35 if right else lx + lw * 0.65 - pw
                if prev["shape"] == "caption":
                    px, py = lx, ly + lh - 2 * prev["edge_width"]   # caption boxes stack, overlapping so no seam shows
                else:
                    py = ly + lh * 0.72
                px = max(x + inset - prev["x"], min(px, x + w - inset - pw - prev["x"]))   # inside the panel
                part.update(x=round(px, 1), y=round(py, 1), w=round(pw, 1), h=round(ph, 1))
                prev.setdefault("parts", []).append(part)
                if prev.get("tail") and line["kind"] != "intercom":   # the tail leaves the first lobe away from the chain
                    prev["tail"][0] = round(prev["w"] * (0.12 if right else 0.88), 1)
                cy = prev["y"] + py + ph + inset * (0.6 if prev["shape"] == "caption" else 1.4)
                continue
            prev_kind, prev_who = line["kind"], line.get("who")
            look = LOOK.get(line["kind"], LOOK["speech"])
            layer = _base("balloon", f"{panel['id']} {line.get('who', '').title()}", text=text, font=FONT, size=round(sz, 2),
                          line=1.15, edge_width=round(max(0.75, sz / 10), 2), tail=None, tail_bend=0.15,
                          seed=random.Random(f"{panel['id']}{text}").randrange(1, 2 ** 31), **look)
            if look["shape"] == "caption":
                layer = _fit_caption(layer, min(w - 2 * inset, max(w * 0.5, sz * 14)))
                layer.update(x=x + inset, y=cy)
            else:
                if text.endswith("!") and line["kind"] == "speech":
                    layer["shape"] = "shout"
                aspect = 1.5 if len(text) < 18 else 1.9 if len(text) < 50 else 2.2   # longer words, wider balloons
                bw, bh = B.fit_size({**layer, "w": aspect, "h": 1}, R.text_lines)
                bw, bh = round(bw + 1, 1), round(bh + 1, 1)
                if line.get("who") != last and last is not None:
                    side = 1 - side
                bx = x + inset if side == 0 else x + w - inset - bw
                layer.update(w=bw, h=bh, x=max(x + inset, min(bx, x + w - inset - bw)), y=cy)
                tip_y = bh + min(bh * 0.8, h * 0.18, max((y + h) - cy - bh - inset, 0))   # a short tail into the picture
                layer["tail"] = [round(bw * (0.35 if side == 0 else 0.65), 1), round(tip_y, 1)] \
                    if line["kind"] != "intercom" else [round(x + w - inset - layer["x"], 1), round(y + inset - cy, 1)]   # at the panel's top corner, where a speaker hangs
                last = line.get("who")
            cy += layer["h"] + inset * (0.6 if look["shape"] == "caption" else 1.4)
            out.append(layer)
        if cy - y <= h * 0.55 or attempt == 5:
            return out, attempt > 0, cy - y > h * 0.9
    return out, True, True


def build(issue, page_size=PAGE, caps=True):
    W, H = page_size
    size = round(min(W, H) / 52, 2)   # about 9 pt on a US comic page
    notes, pages = [], []
    style = issue.get("style")

    if issue.get("cover"):
        side = min(W, H)
        cover = _base("panel", "Cover", x=0, y=0, w=W, h=H, src="", zoom=1, focus=[0.5, 0.5], border=None, border_width=0,
                      fill="#e8e6ee", comic={"ref": "cover", "description": issue["cover"].get("description", "")})
        full = issue.get("title") or ""
        title = full.split(":")[0].split("#")[0].strip()
        layers = [cover, _base("text", "Title", text=title.upper(), font=SFX_FONT, size=round(side / 6.5, 1), align="centre",
                               x=side * 0.05, y=side * 0.05, w=W - side * 0.1, h=side / 6.5 * 1.2, fill="#ffffff",
                               stroke="#111111", stroke_width=round(side / 160, 2))]
        line = full[len(full.split(":")[0].split("#")[0]):].replace(":", "").strip()   # "#1 Wake Up, District 42"
        if line:
            layers.append(_base("text", "Issue line", text=line.upper(), font=SFX_FONT, size=round(side / 20, 1),
                                align="centre", x=side * 0.05, y=side * 0.05 + side / 6.5 * 1.25, w=W - side * 0.1,
                                h=side / 20 * 1.2, fill="#ff3d6e", stroke="#111111", stroke_width=round(side / 260, 2)))
        pages.append({"id": _id(), "name": "Cover", "width": W, "height": H, "print": True, "bleed": 9, "background": "#ffffff",
                      "layers": layers})

    for page in issue.get("pages") or []:
        placed, border = panel_boxes(rows_for(page["panels"]), W, H)
        panels, lettering = [], []
        for p, (x, y, w, h) in placed:
            comic = {"ref": p["id"], "description": p.get("description", ""), "notes": p.get("notes") or "",
                     "tags": (p.get("draw") or {}).get("tags", ""), "style": p.get("style"),
                     "pose": (p.get("draw") or {}).get("pose")}
            if (p.get("draw") or {}).get("klein"):
                comic["prompt"] = p["draw"]["klein"]
            panels.append(_base("panel", f"Panel {p['id']}", x=x, y=y, w=w, h=h, src="", zoom=1, focus=[0.5, 0.5],
                                border="#000000", border_width=border, fill="#e8e6ee", comic=comic))
            layers, shrank, crowded = letter_panel(p, (x, y, w, h), size, caps)
            lettering += layers
            if crowded:
                notes.append(f"{p['id']}: the lettering covers most of the panel; cut words or give it a bigger panel")
            elif shrank:
                notes.append(f"{p['id']}: words made smaller to leave room for the picture")
        pages.append({"id": _id(), "name": f"Page {page['number']}", "width": W, "height": H, "print": True, "bleed": 9,
                      "background": "#ffffff", "layers": panels + lettering})

    doc = {"name": issue.get("title") or "Comic", "pages": pages[:20],
           "comic": {"style": style or {"look": "colour", "strength": 0.55, "spot": "red", "model": "animagine"}}}
    if len(pages) > 20:
        notes.append(f"only the first 20 of {len(pages)} pages fit one design")
    return doc, notes
