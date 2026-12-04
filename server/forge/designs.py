"""Designs: the Design editor's documents (Studio section), shared by the page and agents
through the REST API and MCP, like sprites, songs and films. A save based on an older
revision is refused (409), so a person's edits are never overwritten unseen.

A design is the master copy: every output (PNG, PDF, print PDF in CMYK, SVG, PSD) is made
from it by design_render / design_svg / design_psd, and nothing in it is ever flattened.

One JSON file per design in data/designs/<id>.json:
    {"id", "name", "pages": [page, ...], "colours": ["#rrggbb", ...],
     "brand": brand kit id (brands.py), "template": bool (offered as a template),
     "commercial": bool (made for commercial use: exports warn about non-commercial pictures, licences.py),
     "description", "set" (a group of designs: an issue, a batch of posters; also the Gallery
     collection its exports are kept in), "tags": [...], "updated", "by", "rev"}
Layers and pages may also carry "role" and "colour_role" (brands.py: what a brand kit
replaces when it is applied); the renderers ignore them.
A page (one design can hold a poster and its social card):
    {"id", "name", "width", "height",       points (1/72 inch); on screen pages 1 pt = 1 px
     "print": bool, "bleed": pt,            print pages extend the background into the bleed
     "background": colour or fill or null,
     "layers": [layer, ...]}                bottom to top: the last layer is in front
Every layer has
    "id", "type", "name", "hidden", "locked",
    "x", "y", "w", "h"                      its box in page points (top left of the trim)
    "rotate"                                degrees about the box's centre
    "opacity" 0-1, "blend" (BLENDS),
    "effects": [{"type": "shadow" | "glow" | "blur", "colour", "size", "x", "y", "opacity"}]
         size is a blur radius in points (sigma = size / 2, as CSS)
Types:
    image:  "src" (job:<job>/<file> or upload:<id>), "fit": "fill" | "cover" | "contain",
            "flip": bool
    text:   "text", "font" (PostScript name, see fonts.py), "size" pt, "fill" (colour),
            "align": "left" | "centre" | "right", "line" (line height, times size),
            "spacing" (extra points between letters); w is the wrap width, h follows the text
    shape:  "shape": "rect" | "ellipse" | "line" | "path", "fill", "stroke" (colour or null),
            "stroke_width", "radius" (rect corners), "d" + "view": [w, h] for a path
    vector: "paths": [{"d", "fill"}], "view": [w, h]   traced artwork, scaled to the box
    group:  "layers": [...]                 children keep page coordinates; a group's
            opacity, blend and effects apply to them together
    balloon: comic lettering: "shape" speech | whisper | thought | shout | radio | caption,
            "text", "font", "size", "line", "ink" (word colour), "bg" (fill), "edge" (colour or
            null), "edge_width", "tail" [x, y] tip in the balloon's frame or null, "tail_bend",
            "seed" (the shape's irregularity). Outline in design_balloon.py / js/design/balloon.js.
    panel:  a comic panel: a framed picture. "src" (optional: an empty panel shows "fill"),
            "zoom" 1-8 and "focus" [fx, fy] 0-1 (the picture covers the box, zoomed about the
            point of the picture at focus), "border" (colour or null), "border_width" pt
            (drawn inside the box), "fill" (behind the picture), "comic": {"ref": "2.3",
            "prompt", "tags", "style": null (the issue's) or STYLE, "versions": [src, ...]}
    effect: "plugin" (an ISF effect id, plugins/isf), "params" {input: value}, "time"
            (the moment of a moving effect, seconds): filters the whole page under it.
            Top level only. Drawn in the browser; the editor saves the result as "baked"
            (a picture of the page) so exports have it, with "baked_key" naming what it
            was made from
A design may carry "comic": {"style": STYLE, "script": text} (the issue's default style for
its panels). STYLE = {"look": "colour" | "manga", "strength": 0.2-0.95, "spot": SPOTS,
"model": "animagine" | "illustrious" | "anima" | "anima-aesthetic"}: how tools/anime-redraw redraws the panels.
A colour is "#rrggbb" or "#rrggbbaa". A fill is a colour or
    {"type": "linear" | "radial", "angle": degrees (0 = left to right), "stops": [[0-1, colour], ...]}
"""
import json
import re
import time
import uuid

from .config import CATALOG, DATA

STORE = DATA / "designs"
STORE.mkdir(parents=True, exist_ok=True)
ID = re.compile(r"^[a-z0-9-]{4,40}$")
SRC = re.compile(r"^(job:[0-9]{8}-[0-9]{6}-[0-9a-f]{6}/(?!.*\.\.)[A-Za-z0-9._/-]+"
                 r"|upload:[0-9a-f]{32}\.(png|jpg|webp|gif))$")
COLOUR = re.compile(r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")
TYPES = ("image", "text", "shape", "vector", "group", "effect", "panel", "balloon")
BALLOONS = ("speech", "whisper", "thought", "shout", "radio", "caption")
LOOKS = ("colour", "manga")
SPOTS = ("none", "red", "cyan", "magenta", "gold", "blue", "green")
REDRAW_MODELS = ("animagine", "illustrious", "anima", "anima-aesthetic")
PLUGIN = re.compile(r"^[A-Za-z0-9 _.+()-]{1,80}/[A-Za-z0-9 _.+()-]{1,80}$")
BLENDS = ("normal", "multiply", "screen", "overlay", "darken", "lighten", "color-dodge", "color-burn",
          "hard-light", "soft-light", "difference", "exclusion", "hue", "saturation", "color", "luminosity")
EFFECTS = ("shadow", "glow", "blur")
FITS = ("fill", "cover", "contain")
SHAPES = ("rect", "ellipse", "line", "path")
ALIGNS = ("left", "centre", "right")
MAX_PAGES = 20
MAX_LAYERS = 800
MAX_SIDE = 14400     # PDF's largest page, 200 inches


def presets():
    return json.loads((CATALOG / "design-presets.json").read_text())


def _path(did):
    if not ID.match(did or ""):
        raise ValueError("bad design id")
    return STORE / f"{did}.json"


def listing():
    """Every design, newest first, without its layers."""
    out = []
    for p in STORE.glob("*.json"):
        d = json.loads(p.read_text())
        pages = d.get("pages") or []
        out.append({k: d.get(k) for k in ("id", "name", "description", "set", "tags", "updated", "by", "rev", "brand", "template")}
                   | {"pages": [{k: pg.get(k) for k in ("id", "name", "width", "height", "print")} for pg in pages]})
    return sorted(out, key=lambda d: -(d["updated"] or 0))


def get(did):
    p = _path(did)
    return json.loads(p.read_text()) if p.exists() else None


def walk(layers):
    """Every layer, groups' children included, in drawing order."""
    for layer in layers or []:
        yield layer
        if layer.get("type") == "group":
            yield from walk(layer.get("layers"))


# ---- checks ------------------------------------------------------------------------

def _num(v, lo, hi, what):
    v = float(v)
    if not lo <= v <= hi:
        raise ValueError(f"{what} is {lo} to {hi}")
    return v


def _colour(v, what, none_ok=True):
    if v is None and none_ok:
        return
    if not isinstance(v, str) or not COLOUR.match(v):
        raise ValueError(f"{what} is a colour like #ff8800 or #ff880080")


def _fill(v, what):
    if isinstance(v, dict):
        if v.get("type") not in ("linear", "radial"):
            raise ValueError(f"{what}: a gradient's type is linear or radial")
        stops = v.get("stops") or []
        if not 2 <= len(stops) <= 16:
            raise ValueError(f"{what}: a gradient has 2 to 16 stops")
        for pos, col in stops:
            _num(pos, 0, 1, f"{what} stop")
            _colour(col, f"{what} stop", False)
        _num(v.get("angle", 0), -3600, 3600, f"{what} angle")
    else:
        _colour(v, what)


def _style(style, what):
    if not isinstance(style, dict):
        raise ValueError(f"{what} is an object")
    if style.get("look", "colour") not in LOOKS:
        raise ValueError(f"{what}: look is one of {', '.join(LOOKS)}")
    _num(style.get("strength", 0.55), 0.2, 0.95, f"{what} strength")
    if style.get("spot", "red") not in SPOTS:
        raise ValueError(f"{what}: spot is one of {', '.join(SPOTS)}")
    if style.get("model", "animagine") not in REDRAW_MODELS:
        raise ValueError(f"{what}: model is one of {', '.join(REDRAW_MODELS)}")


def _layer(layer, what):
    t = layer.get("type")
    if t not in TYPES:
        raise ValueError(f"{what}: type is one of {', '.join(TYPES)}")
    for k in ("x", "y"):
        _num(layer.get(k, 0), -MAX_SIDE, 2 * MAX_SIDE, f"{what} {k}")
    for k in ("w", "h"):
        _num(layer.get(k, 1), 0, 4 * MAX_SIDE, f"{what} {k}")
    _num(layer.get("rotate", 0), -3600, 3600, f"{what} rotate")
    _num(layer.get("opacity", 1), 0, 1, f"{what} opacity")
    if layer.get("blend", "normal") not in BLENDS:
        raise ValueError(f"{what}: blend is one of {', '.join(BLENDS)}")
    for e in layer.get("effects") or []:
        if e.get("type") not in EFFECTS:
            raise ValueError(f"{what}: an effect is one of {', '.join(EFFECTS)}")
        _colour(e.get("colour"), f"{what} effect colour")
        _num(e.get("size", 8), 0, 2000, f"{what} effect size")
        _num(e.get("opacity", 1), 0, 1, f"{what} effect opacity")
    if t == "image":
        if not SRC.match(str(layer.get("src", ""))):
            raise ValueError(f"{what}: src is job:<job>/<file> or upload:<id> of a picture, not {layer.get('src')!r}")
        if layer.get("fit", "fill") not in FITS:
            raise ValueError(f"{what}: fit is one of {', '.join(FITS)}")
    elif t == "text":
        if len(str(layer.get("text", ""))) > 5000:
            raise ValueError(f"{what}: text is at most 5000 characters")
        _num(layer.get("size", 24), 1, 2000, f"{what} size")
        _num(layer.get("line", 1.2), 0.5, 5, f"{what} line height")
        _num(layer.get("spacing", 0), -200, 2000, f"{what} spacing")
        _fill(layer.get("fill", "#000000"), f"{what} fill")
        _colour(layer.get("stroke"), f"{what} outline")
        _num(layer.get("stroke_width", 0) or 0, 0, 500, f"{what} outline width")
        if layer.get("align", "left") not in ALIGNS:
            raise ValueError(f"{what}: align is one of {', '.join(ALIGNS)}")
    elif t == "shape":
        if layer.get("shape", "rect") not in SHAPES:
            raise ValueError(f"{what}: shape is one of {', '.join(SHAPES)}")
        _fill(layer.get("fill"), f"{what} fill")
        _colour(layer.get("stroke"), f"{what} stroke")
        _num(layer.get("stroke_width", 0), 0, 1000, f"{what} stroke width")
        _num(layer.get("radius", 0), 0, MAX_SIDE, f"{what} radius")
        if layer.get("shape") == "path" and len(str(layer.get("d", ""))) > 200_000:
            raise ValueError(f"{what}: a path is at most 200000 characters")
    elif t == "effect":
        if not PLUGIN.match(str(layer.get("plugin", ""))):
            raise ValueError(f"{what}: plugin is an ISF effect id like forgehorde/Rain (GET /api/plugins/isf)")
        if not isinstance(layer.get("params", {}), dict) or len(json.dumps(layer.get("params", {}))) > 4000:
            raise ValueError(f"{what}: params is an object of the effect's inputs")
        _num(layer.get("time", 0), 0, 3600, f"{what} time")
        if layer.get("baked") is not None and not SRC.match(str(layer["baked"])):
            raise ValueError(f"{what}: baked is the picture the editor made of the effect, job:<job>/<file> or upload:<id>")
    elif t == "balloon":
        if layer.get("shape", "speech") not in BALLOONS:
            raise ValueError(f"{what}: shape is one of {', '.join(BALLOONS)}")
        if len(str(layer.get("text", ""))) > 2000:
            raise ValueError(f"{what}: at most 2000 characters of words")
        _num(layer.get("size", 12), 1, 2000, f"{what} size")
        for k in ("ink", "edge"):
            _colour(layer.get(k), f"{what} {k}")
        _fill(layer.get("bg"), f"{what} background")
        _num(layer.get("edge_width", 1.5), 0, 200, f"{what} edge width")
        tail = layer.get("tail")
        if tail is not None and not (isinstance(tail, list) and len(tail) == 2):
            raise ValueError(f"{what}: tail is [x, y] (the tip, in the balloon's own frame) or null")
        for v in tail or []:
            _num(v, -100000, 100000, f"{what} tail")
        _num(layer.get("seed", 1), 0, 2 ** 32 - 1, f"{what} seed")
        parts = layer.get("parts")
        if parts is not None:   # linked balloons: more lobes of the same shape, one outline
            if not isinstance(parts, list) or len(parts) > 6:
                raise ValueError(f"{what}: parts is a list of at most 6 linked balloons")
            for part in parts:
                if not isinstance(part, dict) or len(str(part.get("text", ""))) > 2000:
                    raise ValueError(f"{what}: each linked part is {{text, x, y, w, h}}, its text 2000 characters at most")
                for key in ("x", "y"):
                    _num(part.get(key, 0), -100000, 100000, f"{what} part {key}")
                for key in ("w", "h"):
                    _num(part.get(key, 1), 1, 100000, f"{what} part {key}")
    elif t == "panel":
        if layer.get("src") and not SRC.match(str(layer["src"])):
            raise ValueError(f"{what}: src is job:<job>/<file> or upload:<id> of a picture, or empty")
        _num(layer.get("zoom", 1), 1, 8, f"{what} zoom")
        focus = layer.get("focus", [0.5, 0.5])
        if not (isinstance(focus, list) and len(focus) == 2):
            raise ValueError(f"{what}: focus is [x, y], each 0 to 1")
        for v in focus:
            _num(v, 0, 1, f"{what} focus")
        _colour(layer.get("border"), f"{what} border")
        _num(layer.get("border_width", 4), 0, 200, f"{what} border width")
        _colour(layer.get("fill"), f"{what} fill")
        comic = layer.get("comic") or {}
        if not isinstance(comic, dict) or len(json.dumps(comic)) > 40000:
            raise ValueError(f"{what}: comic is an object of at most 40000 characters")
        if comic.get("style") is not None:
            _style(comic["style"], f"{what} style")
        for v in comic.get("versions") or []:
            if not SRC.match(str(v)):
                raise ValueError(f"{what}: each version is job:<job>/<file> or upload:<id>")
    elif t == "vector":
        paths = layer.get("paths") or []
        if len(paths) > 20000 or sum(len(str(p.get("d", ""))) for p in paths) > 4_000_000:
            raise ValueError(f"{what}: at most 20000 paths and 4 MB of path data")
        for p in paths:
            _fill(p.get("fill"), f"{what} path fill")


def check(doc):
    pages = doc.get("pages") or []
    if not 1 <= len(pages) <= MAX_PAGES:
        raise ValueError(f"a design has 1 to {MAX_PAGES} pages")
    count = 0
    for pg in pages:
        _num(pg.get("width", 1200), 1, MAX_SIDE, "page width")
        _num(pg.get("height", 630), 1, MAX_SIDE, "page height")
        _num(pg.get("bleed", 0), 0, 72, "bleed")
        _fill(pg.get("background"), "page background")
        for layer in walk(pg.get("layers")):
            count += 1
            _layer(layer, f"layer {layer.get('name') or layer.get('id')!r}")
            if layer.get("type") == "group" and any(c.get("type") == "effect" for c in walk(layer.get("layers"))):
                raise ValueError("an effect layer filters the whole page, so it cannot sit in a group")
    if count > MAX_LAYERS:
        raise ValueError(f"at most {MAX_LAYERS} layers")
    for c in doc.get("colours") or []:
        _colour(c, "a saved colour", False)
    comic = doc.get("comic")
    if comic is not None:
        if not isinstance(comic, dict) or len(json.dumps(comic)) > 200_000:
            raise ValueError("comic is an object of at most 200000 characters")
        if comic.get("style") is not None:
            _style(comic["style"], "the issue's style")


# ---- storage -----------------------------------------------------------------------

def save(doc, who, base_rev=None):
    """Create (no id) or replace a design. base_rev: the rev the change was made on; an
    older one than stored raises Conflict with the stored design."""
    check(doc)
    did = doc.get("id") or uuid.uuid4().hex[:12]
    stored = get(did) if doc.get("id") else None
    if stored and base_rev is not None and int(base_rev) != stored.get("rev", 0):
        raise Conflict(stored)
    for pg in doc["pages"]:
        pg.setdefault("id", uuid.uuid4().hex[:8])
        for layer in walk(pg.get("layers")):
            layer.setdefault("id", uuid.uuid4().hex[:8])
    out = {k: doc[k] for k in ("pages", "colours", "brand", "template", "commercial", "comic") if k in doc} | _details(doc) | {
        "id": did, "name": (doc.get("name") or "Untitled design")[:80],
        "updated": round(time.time(), 3), "by": who, "rev": (stored or {}).get("rev", 0) + 1}
    tmp = _path(did).with_suffix(".tmp")
    tmp.write_text(json.dumps(out))
    tmp.replace(_path(did))
    return out


def _details(doc):
    """The words about a design: a description, the set it belongs to and its tags (tags as
    Curate keeps them: lower case, single spaces, no repeats)."""
    tags = [" ".join(str(t).strip().lower().split())[:40] for t in (doc.get("tags") or [])]
    return {"description": str(doc.get("description") or "").strip()[:4000],
            "set": " ".join(str(doc.get("set") or "").split())[:80],
            "tags": [t for t in dict.fromkeys(tags) if t]}


def sets():
    """The sets in use, with how many designs each holds."""
    count = {}
    for d in listing():
        if d.get("set"):
            count[d["set"]] = count.get(d["set"], 0) + 1
    return [{"set": k, "designs": v} for k, v in sorted(count.items(), key=lambda kv: kv[0].lower())]


def delete(did):
    p = _path(did)
    if p.exists():
        p.unlink()
        return True
    return False


class Conflict(Exception):
    def __init__(self, stored):
        super().__init__("changed since you opened it")
        self.stored = stored


def sources(doc):
    """Every picture a design uses (its src values), in order."""
    seen = []
    for pg in doc.get("pages") or []:
        for layer in walk(pg.get("layers")):
            for src in [layer.get("src")] + list((layer.get("comic") or {}).get("versions") or []):
                if src and src not in seen:
                    seen.append(src)
    return seen


def page_of(doc, page):
    """A page by id, or by index (int or digits); the first page when page is empty."""
    pages = doc.get("pages") or []
    if page in (None, ""):
        return pages[0]
    for pg in pages:
        if pg.get("id") == page:
            return pg
    if str(page).isdigit() and int(page) < len(pages):
        return pages[int(page)]
    raise ValueError(f"no page {page!r}")
