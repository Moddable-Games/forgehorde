"""A comic issue's script and its pages, linked both ways (no model involved).

The script is Markdown in the shape our issues are written in:
    # Title
    ## Cover                          its description on the next line
    ## Page 1: the crash
    **Panel 1** (wide, close-up). What the panel shows.
    - CAPTION: ...    - NEON: ...    - INTERCOM: ...    - SFX: ...    - ANY NAME: speech
parse() reads it exactly, keeping where each line sits in the text. build() makes the design
(comic_build.py); every piece of lettering then remembers its line: "comic": {"ref": "2.4",
"lines": [{"i": its place in the panel, "kind", "who", "text": the script's words when they last
agreed}, ...]} (the balloon's own words, then each linked part's), and the design its script
("comic": {"script_id"}).

sync() brings the two together, line by line, against the words they last agreed on: a line
changed in the script changes its balloon, a balloon changed by hand changes the script, a line
changed in both is left alone and reported. New lines are lettered, removed ones taken out.
Nothing else on the page moves.
"""
import copy
import difflib
import re

from . import comic_build, design_balloon, design_render, designs, scripts

PAGE = re.compile(r"^## (?:(Cover)|Page (\d+)(?:: (.+))?)\s*$")
PANEL = re.compile(r"^\*\*Panel (\d+)\.?\*\*(?: \(([^)]*)\))?\.? ?(.*)$")
LINE = re.compile(r"^([-*] )([A-Z][A-Z0-9 .'-]*): (.+?)\s*$")
STYLE = re.compile(r"\*\*Style for the issue:\*\* (.+)")
CAST = re.compile(r"^[-*] \*\*(.+?)\*\*: (.+)$", re.M)
LETTERED = {"CAPTION": "caption", "NEON": "neon", "INTERCOM": "intercom", "SFX": "sfx"}


def _style(text):
    m = STYLE.search(text)
    if not m:
        return None
    said = m.group(1).lower()
    strength = re.search(r"\b0\.\d+", said)
    return {"look": "manga" if "manga" in said.split(".")[0] or "black and white" in said else "colour",
            "strength": min(0.95, max(0.2, float(strength.group(0)))) if strength else 0.55, "spot": "red", "model": "animagine"}


def parse(text):
    """The issue as comic_build takes it; every line also has "span", where its words sit in the text."""
    first = next((l for l in text.splitlines() if l.startswith("# ")), "")
    issue = {"title": first.lstrip("# ").strip(), "style": _style(text), "cover": None, "pages": [],
             "cast": {n: d for n, d in CAST.findall(text)}}
    page = panel = None
    cover, at = False, 0
    for raw in text.splitlines(keepends=True):
        line = raw.rstrip()
        if m := PAGE.match(line):
            cover, panel, page = bool(m.group(1)), None, None
            if not cover:
                page = {"number": int(m.group(2)), "title": (m.group(3) or "").strip(), "panels": []}
                issue["pages"].append(page)
        elif line.startswith("## "):
            page = panel = None   # notes after the pages
            cover = False
        elif cover and line and not issue["cover"] and not line.startswith(("---", "#")):
            issue["cover"] = {"description": line}
        elif page and (m := PANEL.match(line)):
            notes = m.group(2) or ""
            panel = {"id": f"{page['number']}.{m.group(1)}", "notes": notes, "description": m.group(3).strip(), "lines": []}
            if "manga" in notes.lower():
                panel["style"] = {"look": "manga", "strength": 0.75, "spot": "red", "model": "animagine"}
            page["panels"].append(panel)
        elif panel and (m := LINE.match(line)):
            who = m.group(2).strip()
            panel["lines"].append({"kind": LETTERED.get(who, "speech"), "who": who, "text": m.group(3),
                                   "span": [at + m.start(3), at + m.end(3)]})
        at += len(raw)
    seen = [p["id"] for pg in issue["pages"] for p in pg["panels"]]
    twice = sorted({i for i in seen if seen.count(i) > 1})
    if twice:
        raise ValueError(f"the script has panel {', '.join(twice)} twice: number them first")
    return issue


def panels_of(issue):
    return {p["id"]: p for pg in issue["pages"] for p in pg["panels"]}


# ---- linking lettering to lines ----------------------------------------------------------

def _entry(i, line):
    return {"i": i, "kind": line["kind"], "who": line["who"], "text": line["text"]}


def _pieces(layer):
    """The words of a lettering layer: its own, then each linked part's."""
    return [layer.get("text", "")] + [p.get("text", "") for p in layer.get("parts") or []]


def _same(a, b):
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()


def link(doc, issue, script_id):
    """Tie a design's lettering to the script's lines: by panel ("2.4 Neon" is in 2.4), then by
    their words. Returns how many lines found no lettering."""
    refs, missing = panels_of(issue), 0
    for page in doc["pages"]:
        for ref, panel in refs.items():
            layers = [l for l in designs.walk(page["layers"]) if l["type"] in ("balloon", "text")
                      and ((l.get("comic") or {}).get("ref") == ref or str(l.get("name", "")).startswith(f"{ref} "))]
            if not layers and not any((l.get("comic") or {}).get("ref") == ref for l in page["layers"] if l["type"] == "panel"):
                continue
            free = list(enumerate(panel["lines"]))
            for layer in layers:
                lines = []
                for words in _pieces(layer):
                    hit = next(((i, l) for i, l in free if _same(l["text"], words)), None)
                    if not hit:   # changed since: the closest line left, if it is close
                        near = max(free, key=lambda x: difflib.SequenceMatcher(None, x[1]["text"].casefold(), words.casefold()).ratio(), default=None)
                        if near and difflib.SequenceMatcher(None, near[1]["text"].casefold(), words.casefold()).ratio() > 0.6:
                            hit = near
                    if hit:
                        free.remove(hit)
                    lines.append(_entry(*hit) if hit else None)
                if any(lines):
                    layer["comic"] = {**(layer.get("comic") or {}), "ref": ref, "lines": lines}
            missing += len(free)
    doc["comic"] = {**(doc.get("comic") or {}), "script_id": script_id}
    return missing


def build(script, who, caps=True):
    """A new design from a script: {id, rev, notes}."""
    issue = parse(script["text"])
    if not issue["pages"]:
        raise ValueError("no pages found: a page starts with \"## Page 1: its title\", a panel with \"**Panel 1**\"")
    doc, notes = comic_build.build(issue, caps=caps)
    link(doc, issue, script["id"])
    doc["comic"]["caps"] = caps
    doc.setdefault("set", doc["name"])
    saved = designs.save(doc, who)
    return {"id": saved["id"], "rev": saved["rev"], "notes": notes}


# ---- both ways ---------------------------------------------------------------------------

EDGES = ".,!?\"'():;*-"


def _vocabulary(text):
    """How the script writes each word: names and acronyms keep their capitals. Counted over the
    whole text, first words of sentences left out (their capital says nothing)."""
    counts = {}
    for line in text.splitlines():
        start = True
        for w in line.split():
            core = w.strip(EDGES)
            if core and not start:
                counts.setdefault(core.casefold(), {}).setdefault(core, 0)
                counts[core.casefold()][core] += 1
            start = w.endswith((".", "!", "?", ":", "**")) or (start and not core)
    return {k: max(v, key=v.get) for k, v in counts.items()}


def _recase(new, old, vocabulary):
    """Words lettered in capitals, as the script writes them."""
    if new != new.upper() or old == old.upper():
        return new
    out = []
    for w in new.split(" "):
        core = w.strip(EDGES)
        out.append(w.replace(core, vocabulary.get(core.casefold(), core.lower())) if core else w)
    text = re.sub(r"\bi\b", "I", " ".join(out))
    return re.sub(r"(^|[.!?]\s+)([\"'(]*)([a-z])", lambda m: m.group(1) + m.group(2) + m.group(3).upper(), text)


def _fit(layer):
    """The balloon made just big enough for its words, when they no longer fit."""
    if design_balloon.fits({**layer, "parts": None}, design_render.text_lines)[0]:
        return layer["w"], layer["h"]
    probe = {**layer, "parts": None, "tail": None}
    if layer["shape"] == "caption":
        return layer["w"], comic_build._fit_caption(probe, layer["w"])["h"]
    w, h = design_balloon.fit_size({**probe, "w": layer["w"] / max(layer["h"], 1), "h": 1}, design_render.text_lines)
    return round(w + 1, 1), round(h + 1, 1)


def _set_words(layer, k, words):
    """Piece k of a lettering layer says `words` now, its box grown about its middle if need be."""
    if layer["type"] != "balloon":
        layer["text"] = words
        return
    if k == 0:
        layer["text"] = words
        w, h = _fit(layer)
        dx, dy = (w - layer["w"]) / 2, h - layer["h"]
        layer["x"], layer["w"], layer["h"] = layer["x"] - dx, w, h
        for p in layer.get("parts") or []:   # the linked parts stay under it
            p["x"], p["y"] = p["x"] + dx, p["y"] + dy
        if layer.get("tail"):
            layer["tail"] = [layer["tail"][0] + dx, layer["tail"][1] + dy]
        return
    part = layer["parts"][k - 1]
    part["text"] = words
    w, h = _fit(design_balloon.part_layer(layer, k - 1))
    dx, dy = (w - part["w"]) / 2, h - part["h"]
    part["x"], part["w"], part["h"] = part["x"] - dx, w, h
    for p in layer["parts"][k:]:
        p["y"] += dy


def _drop(page, layer, k):
    """Take piece k out of a lettering layer; the layer goes with its last piece."""
    lines, parts = layer["comic"]["lines"], layer.get("parts") or []
    if not parts:
        found = _holder(page["layers"], layer["id"])
        found.remove(layer)
        return
    lines.pop(k)
    if k:
        parts.pop(k - 1)
        return
    first = parts.pop(0)   # the first linked part becomes the balloon
    layer["x"], layer["y"] = layer["x"] + first["x"], layer["y"] + first["y"]
    for p in parts:
        p["x"], p["y"] = p["x"] - first["x"], p["y"] - first["y"]
    if layer.get("tail"):
        layer["tail"] = [layer["tail"][0] - first["x"], layer["tail"][1] - first["y"]]
    layer.update(text=first["text"], w=first["w"], h=first["h"])


def _holder(layers, layer_id):
    """The list (the page's or a group's) that holds a layer."""
    for l in layers:
        if l["id"] == layer_id:
            return layers
        if l["type"] == "group" and (got := _holder(l.get("layers") or [], layer_id)):
            return got
    return None


def _match(old, new):
    """Old line index -> new line index for a panel's lines: same words first, then what stands
    in the same place between them and is said by the same voice."""
    key = lambda l: (l["who"], l["text"])
    pairs = {}
    ops = difflib.SequenceMatcher(None, [key(l) for l in old], [key(l) for l in new], autojunk=False).get_opcodes()
    for op, a1, a2, b1, b2 in ops:
        if op == "equal":
            pairs.update(zip(range(a1, a2), range(b1, b2)))
        elif op == "replace":
            free = list(range(b1, b2))
            for a in range(a1, a2):
                hit = next((b for b in free if new[b]["who"] == old[a]["who"]), None)
                if hit is not None:
                    pairs[a] = hit
                    free = [b for b in free if b > hit]
    return pairs


def _letter_new(page, panel_layer, ref, line, i, size, caps):
    """One new line, lettered like the rest of its panel, under what is already there."""
    box = (panel_layer["x"], panel_layer["y"], panel_layer["w"], panel_layer["h"])
    made, _, _ = comic_build.letter_panel({"id": ref, "lines": [line]}, box, size, caps)
    layer = made[0]
    mine = [l for l in designs.walk(page["layers"]) if (l.get("comic") or {}).get("ref") == ref and l["type"] == "balloon"]
    if mine and layer["type"] == "balloon":
        bottom = max(max([l["y"] + l["h"]] + [l["y"] + p["y"] + p["h"] for p in l.get("parts") or []]) for l in mine)
        layer["y"] = min(bottom + 4, box[1] + box[3] - layer["h"] - 3)
    layer["comic"] = {"ref": ref, "lines": [_entry(i, line)]}
    page["layers"].append(layer)


def merge(doc, text):
    """The design and the script's text brought together: (design, text, notes). Neither input
    is changed."""
    doc, issue = copy.deepcopy(doc), parse(text)
    caps = (doc.get("comic") or {}).get("caps", True)
    notes, edits = [], []   # edits: (span, new words) in the script
    vocabulary = _vocabulary(text)
    wanted = panels_of(issue)
    placed = {}             # ref -> (page, panel layer)
    for page in doc["pages"]:
        for l in designs.walk(page["layers"]):
            ref = (l.get("comic") or {}).get("ref")
            if l["type"] == "panel" and ref and ref != "cover":
                placed[ref] = (page, l)
    skip = set()
    for pg in issue["pages"]:   # a panel added or taken out renumbers the rest: the layout comes first
        have = {r for r in placed if r.split(".")[0] == str(pg["number"])}
        want = {p["id"] for p in pg["panels"]}
        if not have:   # a design of some pages only
            continue
        if have != want:
            skip |= have | want
            notes.append(f"page {pg['number']} has {len(want)} panels in the script and {len(have)} in the design: "
                         "its lines were left alone, change its layout first")
    for ref in sorted(set(placed) - set(wanted) - skip):
        notes.append(f"panel {ref} is no longer in the script; it stays in the design")
    for ref, panel in wanted.items():
        if ref in skip or ref not in placed:
            continue
        page, box = placed[ref]
        data = box["comic"]
        if (data.get("description", ""), data.get("notes") or "") != (panel["description"], panel["notes"]):
            data.update(description=panel["description"], notes=panel["notes"])
            notes.append(f"{ref}: what the panel shows has changed" + ("; its picture is the earlier one" if box.get("src") else ""))
        known, seen = [], set()   # (entry, layer, piece), in the order of the lines
        for l in designs.walk(page["layers"]):
            info = l.get("comic") or {}
            if info.get("ref") != ref or l["type"] == "panel":
                continue
            for k, e in enumerate(info.get("lines") or []):
                if e and e["i"] not in seen and k < len(_pieces(l)):
                    seen.add(e["i"])
                    known.append((e, l, k))
        known.sort(key=lambda x: x[0]["i"])
        lines = panel["lines"]
        pairs = _match([e for e, _, _ in known], lines)
        shown = lambda line: line["text"].upper() if caps and line["kind"] != "sfx" else line["text"]
        gone = []
        for a, (e, layer, k) in enumerate(known):
            now = _pieces(layer)[k]
            by_hand = not _same(now, e["text"])
            if a not in pairs:
                if by_hand:
                    notes.append(f"{ref}: \"{now[:60]}\" was changed here and taken out of the script; it stays")
                else:
                    gone.append((layer, k, e))
                continue
            line = lines[pairs[a]]
            moved = line["text"] != e["text"]
            if by_hand and moved and not _same(now, line["text"]):
                notes.append(f"{ref}: changed in both places, left alone. Script: \"{line['text'][:80]}\". Page: \"{now[:80]}\"")
                e["i"] = pairs[a]
                continue
            if by_hand and not moved:
                words = " ".join((_recase(now, e["text"], vocabulary) if caps else now).split())
                edits.append((line["span"], words))
                notes.append(f"{ref}: script now says \"{words[:80]}\"")
                e.update(i=pairs[a], text=words)
                continue
            if moved and not by_hand:
                _set_words(layer, k, shown(line))
                notes.append(f"{ref}: page now says \"{line['text'][:80]}\"")
            e.update(i=pairs[a], text=line["text"], who=line["who"], kind=line["kind"])
        for layer, k, e in sorted(gone, key=lambda g: -g[1]):   # the last pieces first, so places hold
            _drop(page, layer, k)
            notes.append(f"{ref}: taken out \"{e['text'][:80]}\"")
        sizes = [l["size"] for l in designs.walk(page["layers"]) if l["type"] == "balloon"]
        for i, line in enumerate(lines):
            if i not in pairs.values():
                _letter_new(page, box, ref, line, i, max(sizes, default=round(min(page["width"], page["height"]) / 52, 2)), caps)
                notes.append(f"{ref}: added \"{line['text'][:80]}\"")
    for (a, b), words in sorted(edits, reverse=True):
        text = text[:a] + words + text[b:]
    return doc, text, notes


def sync(design_id, who, script_id=None):
    """Bring a design and its script together and save what changed: {notes, design_rev,
    script_rev, script_id}. script_id links a design that has none yet."""
    doc = designs.get(design_id)
    if not doc:
        raise ValueError("no such design")
    sid = script_id or (doc.get("comic") or {}).get("script_id")
    script = scripts.get(sid) if sid else None
    if not script:
        raise ValueError("this design has no script linked" if not sid else "its script is no longer there")
    base, before, notes = copy.deepcopy(doc), script["text"], []
    if (doc.get("comic") or {}).get("script_id") != sid:
        link(doc, parse(before), sid)
        doc["comic"].setdefault("caps", True)
        linked = sum(1 for p in doc["pages"] for l in designs.walk(p["layers"]) if (l.get("comic") or {}).get("lines"))
        notes.append(f"linked: {linked} pieces of lettering found their lines")
    out, text, more = merge(doc, before)
    saved = designs.save(out, who, doc["rev"]) if out != base else doc
    if text != before:
        script = scripts.save({**script, "text": text}, who, script["rev"])
    return {"notes": notes + more, "design_rev": saved["rev"], "script_rev": script["rev"], "script_id": sid}


def plan(script):
    """The script's panel plan for its page: the issue, and the designs built from it with each
    panel's picture: {issue, designs: [{id, name, panels: {ref: src}}]}."""
    issue = parse(script["text"])
    made = []
    for d in designs.listing():
        doc = designs.get(d["id"])
        if (doc.get("comic") or {}).get("script_id") == script["id"]:
            made.append({"id": d["id"], "name": d["name"], "panels": {
                l["comic"]["ref"]: l.get("src") or "" for p in doc["pages"] for l in designs.walk(p["layers"])
                if l["type"] == "panel" and (l.get("comic") or {}).get("ref")}})
    return {"issue": issue, "designs": made}
