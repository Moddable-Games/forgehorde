"""Sprites: the Sprite editor's documents (Studio section), shared by the page
and agents through the REST API, so a person and an agent can open, change and
save the same sprite.

One JSON file per sprite in data/sprites/<id>.json:
    {"id", "name", "width", "height", "fps", "palette": ["#rrggbb", ...],
     "layers": [{"id", "name", "visible", "opacity"}],          bottom to top
     "frames": [{"cels": {"<layer id>": "data:image/png;base64,..."}, "ms": 120}],   ms optional (else 1000/fps)
     "tags": [{"name", "from", "to"}],      named frame ranges, frame indexes (both included)
     "sheet": "data:image/png;base64,...",   all frames in one row, flattened (optional)
     "updated": unix seconds, "by": who saved last, "rev": save count}
A cel missing from a frame is an empty (transparent) cel. Saving passes the rev
it was based on; a save based on an older rev is refused (409), so neither side
overwrites the other's work unseen.
"""
import base64
import json
import re
import time
import uuid

from .config import DATA

STORE = DATA / "sprites"
STORE.mkdir(parents=True, exist_ok=True)
ID = re.compile(r"^[a-z0-9-]{4,40}$")
MAX_SIDE = 512          # px per side: pixel art, not paintings
MAX_FRAMES = 128
MAX_LAYERS = 32
PNG = "data:image/png;base64,"


def _path(sid):
    if not ID.match(sid or ""):
        raise ValueError("bad sprite id")
    return STORE / f"{sid}.json"


def listing():
    """Every sprite, newest first, without pixel data (the sheet is fetched on its own)."""
    out = []
    for p in STORE.glob("*.json"):
        d = json.loads(p.read_text())
        out.append({k: d.get(k) for k in ("id", "name", "width", "height", "fps", "updated", "by", "rev")}
                   | {"frames": len(d.get("frames", [])), "layers": len(d.get("layers", []))})
    return sorted(out, key=lambda d: -(d["updated"] or 0))


def get(sid):
    p = _path(sid)
    return json.loads(p.read_text()) if p.exists() else None


def _check(doc):
    w, h = int(doc.get("width", 0)), int(doc.get("height", 0))
    if not (1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE):
        raise ValueError(f"width and height are 1 to {MAX_SIDE} px")
    layers, frames = doc.get("layers") or [], doc.get("frames") or []
    if not 1 <= len(layers) <= MAX_LAYERS or not 1 <= len(frames) <= MAX_FRAMES:
        raise ValueError(f"1 to {MAX_LAYERS} layers and 1 to {MAX_FRAMES} frames")
    ids = {l["id"] for l in layers}
    for f in frames:
        for lid, cel in (f.get("cels") or {}).items():
            if lid not in ids:
                raise ValueError(f"a cel names layer {lid}, which the sprite does not have")
            if not cel.startswith(PNG):
                raise ValueError("cels are PNG data URLs")
            base64.b64decode(cel[len(PNG):], validate=True)
    for f in frames:
        if "ms" in f and not 10 <= int(f["ms"]) <= 10000:
            raise ValueError("a frame's ms is 10 to 10000")
    for t in doc.get("tags") or []:
        if not str(t.get("name", "")).strip() or not 0 <= int(t["from"]) <= int(t["to"]) < len(frames):
            raise ValueError("a tag is {name, from, to} with frame indexes in order")
    for c in doc.get("palette") or []:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", c):
            raise ValueError("palette colours are #rrggbb")


def save(doc, who, base_rev=None):
    """Create (no id) or replace a sprite. base_rev: the rev the change was made on;
    an older one than stored raises Conflict with the stored sprite."""
    _check(doc)
    sid = doc.get("id") or uuid.uuid4().hex[:12]
    stored = get(sid) if doc.get("id") else None
    if stored and base_rev is not None and int(base_rev) != stored.get("rev", 0):
        raise Conflict(stored)
    keep = ("name", "width", "height", "fps", "palette", "layers", "frames", "tags", "sheet")
    out = {k: doc[k] for k in keep if k in doc} | {
        "id": sid, "name": (doc.get("name") or "Untitled sprite")[:80], "fps": int(doc.get("fps") or 8),
        "updated": round(time.time(), 3), "by": who, "rev": (stored or {}).get("rev", 0) + 1}
    tmp = _path(sid).with_suffix(".tmp")
    tmp.write_text(json.dumps(out))
    tmp.replace(_path(sid))
    return out


def delete(sid):
    p = _path(sid)
    if p.exists():
        p.unlink()
        return True
    return False


def sheet_png(sid):
    """The flattened sheet as PNG bytes, or None."""
    d = get(sid)
    if not d or not (d.get("sheet") or "").startswith(PNG):
        return None
    return base64.b64decode(d["sheet"][len(PNG):])


class Conflict(Exception):
    def __init__(self, stored):
        super().__init__("changed since you opened it")
        self.stored = stored


def publish(sid, data, who):
    """A sprite into the Gallery as a finished job (renders.keep): its animation as a GIF
    (or its one frame as a PNG) from the editor, plus the stored sheet PNG."""
    from . import renders
    doc = get(sid)
    if not doc:
        raise ValueError("no such sprite")
    stem = renders.stem(doc["name"], "sprite")
    if data[:6] in (b"GIF87a", b"GIF89a"):
        original = f"{stem}.gif"
    elif data.startswith(b"\x89PNG"):
        original = f"{stem}-frame.png"
    else:
        raise ValueError("a sprite render is a GIF or a PNG")
    sheet = sheet_png(sid)
    return renders.keep("sprite-editor", doc["name"], original, data, None, None,
                        {"sprite": sid, "rev": doc.get("rev")},
                        {"sprite": sid, "rev": doc.get("rev"), "width": doc["width"], "height": doc["height"],
                         "frames": len(doc["frames"]), "tags": doc.get("tags") or []},
                        who, "Sprites", extra={f"{stem}-sheet.png": sheet} if sheet else None)
