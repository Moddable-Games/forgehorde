"""Brand kits and templates for the Design editor.

A brand kit (data/brands/<id>.json) is what makes designs look like one organisation's:
    {"id", "name", "colours": {"primary", "secondary", "accent", "background", "text"} (each
     "#rrggbb"), "extra": ["#rrggbb", ...], "heading_font", "body_font" (PostScript names),
     "logos": [picture src, ...], "updated", "by", "rev"}

A template is a design whose layers say what they are for, so any kit can be applied to it:
    text layers     "role": "heading" | "body"      -> the kit's heading or body font
    any layer       "colour_role": a kit colour name -> its fill (text, shape) or every path
                                                       of a traced vector; text on a panel uses
                                                       on-primary / on-secondary / on-accent,
                                                       the kit colour that reads best on it
    image layers    "role": "logo"                  -> the kit's first logo, fitted inside
    a page          "colour_role" on the page       -> its background
Starter templates live in catalog/design-templates.json; any saved design marked
"template": true is offered too. Applying a kit only writes plain values (fonts, colours,
pictures), so the renderers never need to know about roles, and a design without roles
gets its fonts by size (the largest text is the heading) and nothing else changed.
"""
import copy
import json
import re
import time
import uuid

from . import designs
from .config import CATALOG, DATA

STORE = DATA / "brands"
STORE.mkdir(parents=True, exist_ok=True)
ROLES = ("primary", "secondary", "accent", "background", "text")
ID = re.compile(r"^[a-z0-9-]{4,40}$")


def _path(bid):
    if not ID.match(bid or ""):
        raise ValueError("bad brand kit id")
    return STORE / f"{bid}.json"


def listing():
    return sorted((json.loads(p.read_text()) for p in STORE.glob("*.json")), key=lambda b: b["name"].lower())


def get(bid):
    p = _path(bid)
    return json.loads(p.read_text()) if p.exists() else None


def check(kit):
    if not str(kit.get("name") or "").strip():
        raise ValueError("a brand kit needs a name")
    colours = kit.get("colours") or {}
    for role in ROLES:
        designs._colour(colours.get(role), f"the {role} colour", False)
    for c in kit.get("extra") or []:
        designs._colour(c, "an extra colour", False)
    if len(kit.get("extra") or []) > 24:
        raise ValueError("at most 24 extra colours")
    from . import fonts
    for key in ("heading_font", "body_font"):
        fonts.find(kit.get(key) or fonts.DEFAULT)   # ValueError when it is not on this machine
    logos = kit.get("logos") or []
    if len(logos) > 12:
        raise ValueError("at most 12 logos")
    for src in logos:
        if not designs.SRC.match(str(src)):
            raise ValueError(f"a logo is job:<job>/<file> or upload:<id> of a picture, not {src!r}")


def save(kit, who, base_rev=None):
    check(kit)
    bid = kit.get("id") or uuid.uuid4().hex[:12]
    stored = get(bid) if kit.get("id") else None
    if stored and base_rev is not None and int(base_rev) != stored.get("rev", 0):
        raise designs.Conflict(stored)
    from . import fonts
    out = {"id": bid, "name": kit["name"].strip()[:80], "colours": {r: kit["colours"][r] for r in ROLES},
           "extra": list(kit.get("extra") or []), "heading_font": kit.get("heading_font") or fonts.DEFAULT,
           "body_font": kit.get("body_font") or fonts.DEFAULT, "logos": list(kit.get("logos") or []),
           "updated": round(time.time(), 3), "by": who, "rev": (stored or {}).get("rev", 0) + 1}
    tmp = _path(bid).with_suffix(".tmp")
    tmp.write_text(json.dumps(out))
    tmp.replace(_path(bid))
    return out


def delete(bid):
    p = _path(bid)
    if p.exists():
        p.unlink()
        return True
    return False


# ---- applying a kit ------------------------------------------------------------------

def _luminance(hex_colour):
    r, g, b = (int(hex_colour[k:k + 2], 16) / 255 for k in (1, 3, 5))
    lin = lambda v: v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(a, b):
    """WCAG contrast ratio of two colours (1 to 21)."""
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def palette(kit):
    """The kit's colours plus the derived ones templates use for text on a coloured panel:
    on-primary, on-secondary, on-accent (whichever of the kit's text and background colours
    reads better on it)."""
    c = dict(kit["colours"])
    for role in ("primary", "secondary", "accent"):
        c[f"on-{role}"] = max((c["text"], c["background"]), key=lambda x: contrast(x, c[role]))
    return c


def apply(doc, kit):
    """A copy of `doc` in the kit's fonts, colours and logo. Returns (design, notes)."""
    from . import design_render
    doc = copy.deepcopy(doc)
    c = palette(kit)
    notes = []
    for pg in doc["pages"]:
        if pg.get("colour_role") in c:
            pg["background"] = c[pg["colour_role"]]
        texts = [l for l in designs.walk(pg.get("layers")) if l.get("type") == "text"]
        roleless = [l for l in texts if l.get("role") not in ("heading", "body")]
        biggest = max((float(l.get("size", 24)) for l in roleless), default=0)
        for layer in designs.walk(pg.get("layers")):
            t, role, cr = layer.get("type"), layer.get("role"), layer.get("colour_role")
            if t == "text":
                if role is None:   # no role: the largest text on the page counts as a heading
                    role = "heading" if float(layer.get("size", 24)) >= biggest * 0.8 else "body"
                layer["font"] = kit["heading_font"] if role == "heading" else kit["body_font"]
                if cr in c:
                    layer["fill"] = c[cr]
                h = design_render.text_height(layer)
                if h:
                    layer["h"] = round(h, 1)
            elif t == "shape" and cr in c and role != "logo":
                layer["fill"] = c[cr]
            elif t == "vector" and cr in c:
                for p in layer.get("paths") or []:
                    p["fill"] = c[cr]
            elif role == "logo" and t in ("image", "shape"):
                # a template's logo slot (often a placeholder shape) becomes the kit's logo,
                # fitted inside the slot's box
                if kit.get("logos"):
                    for k in ("shape", "fill", "stroke", "stroke_width", "radius", "d", "view", "colour_role"):
                        layer.pop(k, None)
                    layer.update({"type": "image", "src": kit["logos"][0], "fit": "contain"})
                else:
                    notes.append(f"{kit['name']} has no logo yet: {layer.get('name') or 'the logo'} kept as it was")
            if cr in c and t != "text":
                for e in layer.get("effects") or []:
                    if e.get("type") == "glow":
                        e["colour"] = c["accent"]
    doc["brand"] = kit["id"]
    doc["colours"] = list(dict.fromkeys([kit["colours"][r] for r in ROLES] + list(kit.get("extra") or [])))
    return doc, notes


# ---- templates -----------------------------------------------------------------------

def _starters():
    p = CATALOG / "design-templates.json"
    return json.loads(p.read_text()) if p.exists() else []


def templates():
    """Starter templates and saved designs marked as templates: [{id, name, starter, pages}]."""
    out = [{"id": f"starter:{t['key']}", "name": t["name"], "starter": True, "about": t.get("about", ""),
            "pages": [{k: pg.get(k) for k in ("name", "width", "height", "print")} for pg in t["pages"]]}
           for t in _starters()]
    for d in designs.listing():
        if d.get("template"):
            out.append({"id": d["id"], "name": d["name"], "starter": False, "about": (d.get("description") or "")[:60], "pages": d["pages"]})
    return out


def template(tid):
    if tid.startswith("starter:"):
        found = next((t for t in _starters() if t["key"] == tid[8:]), None)
    else:
        found = designs.get(tid)
        found = found if found and found.get("template") else None
    if not found:
        raise ValueError(f"no template {tid!r}")
    return copy.deepcopy(found)


def from_template(tid, who, brand=None, name=None):
    """A new design from a template, with a brand kit applied when one is given."""
    doc = template(tid)
    notes = []
    for k in ("id", "rev", "updated", "by", "template", "key", "about"):
        doc.pop(k, None)
    for pg in doc["pages"]:
        pg.pop("id", None)
        for layer in designs.walk(pg.get("layers")):
            layer.pop("id", None)
    if brand:
        kit = get(brand)
        if not kit:
            raise ValueError(f"no brand kit {brand!r}")
        doc, notes = apply(doc, kit)
    from . import design_render
    for pg in doc["pages"]:   # text boxes follow their words in whatever font they ended up in
        for layer in designs.walk(pg.get("layers")):
            if layer.get("type") == "text" and (h := design_render.text_height(layer)):
                layer["h"] = round(h, 1)
    doc["name"] = (name or doc.get("name") or "Untitled design")[:80]
    return designs.save(doc, who), notes


def suggest(doc):
    """A brand kit drawn from a design: the colours its pages actually show (rendered small
    and reduced to a few, so pictures count too) and the fonts of its largest and smallest
    text."""
    import colorsys
    import io
    from collections import Counter
    from PIL import Image
    from . import design_render, fonts
    seen, sizes, glows = Counter(), [], Counter()
    for pg in doc.get("pages") or []:
        k = 240 / max(float(pg["width"]), float(pg["height"]))
        img = Image.open(io.BytesIO(design_render.raster(pg, k, "png"))).convert("RGB")
        q = img.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
        pal = q.getpalette()
        for count, idx in q.getcolors():
            seen["#%02x%02x%02x" % tuple(pal[idx * 3:idx * 3 + 3])] += count
        for layer in designs.walk(pg.get("layers")):
            for e in layer.get("effects") or []:
                if e.get("type") == "glow" and e.get("colour"):
                    glows[e["colour"][:7].lower()] += 1
            if layer.get("type") == "text":
                f = layer.get("fill")
                sizes.append((float(layer.get("size", 24)), layer.get("font") or fonts.DEFAULT,
                              f[:7].lower() if isinstance(f, str) else "#000000"))
    sizes.sort(reverse=True)
    order = [c for c, _ in seen.most_common()]
    background = order[0] if order else "#ffffff"
    text = sizes[-1][2] if sizes else max(order or ["#111111"], key=lambda c: contrast(c, background))
    if contrast(text, background) < 3:   # the text sat on a picture: pick what reads on the background
        text = max(order + ["#111111", "#ffffff"], key=lambda c: contrast(c, background))
    def sat(c):
        r, g, b = (int(c[k:k + 2], 16) / 255 for k in (1, 3, 5))
        return colorsys.rgb_to_hls(r, g, b)[2]
    def far(c, others):   # not too close to a colour already used
        return all(sum((int(c[k:k + 2], 16) - int(o[k:k + 2], 16)) ** 2 for k in (1, 3, 5)) > 40 ** 2 for o in others)
    used = [background, text]
    rest = [c for c in order if far(c, used)]
    # a glow is a chosen accent even when it covers few pixels
    accent = glows.most_common(1)[0][0] if glows else max(rest, key=sat) if rest else (sizes[0][2] if sizes else "#ff8800")
    rest = [c for c in rest if c != accent]
    primary = rest[0] if rest else accent
    secondary = next((c for c in rest[1:] if far(c, [primary])), "#444444")
    return {"name": f"{doc.get('name') or 'Design'} kit",
            "colours": {"background": background, "text": text, "primary": primary, "secondary": secondary, "accent": accent},
            "extra": [c for c in order if c not in (background, text, primary, secondary, accent)][:8],
            "heading_font": sizes[0][1] if sizes else fonts.DEFAULT,
            "body_font": sizes[-1][1] if sizes else fonts.DEFAULT, "logos": []}
