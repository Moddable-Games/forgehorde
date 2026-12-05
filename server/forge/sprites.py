"""Sprites: the Sprite editor's documents (Studio section), shared by the page
and agents through the REST API, so a person and an agent can open, change and
save the same sprite.

One JSON file per sprite in data/sprites/<id>.json:
    {"id", "name", "width", "height", "fps", "palette": ["#rrggbb", ...],
     "layers": [{"id", "name", "visible", "opacity"}],          bottom to top
     "frames": [{"cels": {"<layer id>": "data:image/png;base64,..."}, "ms": 120}],   ms optional (else 1000/fps)
     "tags": [{"name", "from", "to"}],      named frame ranges, frame indexes (both included)
     "moves": [{"id", "layer", "from", "to", "dx", "dy", "o0", "o1", "ease", "carry", "shape", "frames",
                "before": {"<frame index>": PNG data URL}, "after": {"<frame index>": fingerprint}}],
                                            layer moves, kept so they can be changed later (js/sprite/motion.js)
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
    moves = doc.get("moves") or []
    if len(moves) > MAX_FRAMES:
        raise ValueError(f"at most {MAX_FRAMES} moves")
    for m in moves:
        if m.get("layer") not in ids or not 0 <= int(m["from"]) < int(m["to"]) < int(m["frames"]):
            raise ValueError("a move is {layer, from, to, frames, ...} on one of the sprite's layers, frames in order")
        if not all(abs(int(m[k])) <= 4096 for k in ("dx", "dy")) or not all(0 <= float(m[k]) <= 1 for k in ("o0", "o1")):
            raise ValueError("a move's dx, dy are within 4096 px and its opacities 0 to 1")
        for cel in (m.get("before") or {}).values():
            if not str(cel).startswith(PNG):
                raise ValueError("a move's frames before it are PNG data URLs")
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
    keep = ("name", "width", "height", "fps", "palette", "layers", "frames", "tags", "moves", "sheet")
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
    extra = {f"{stem}-sheet.png": sheet} if sheet else {}
    if sheet:
        extra |= pack(doc, sheet)
    return renders.keep("sprite-editor", doc["name"], original, data, None, None,
                        {"sprite": sid, "rev": doc.get("rev")},
                        {"sprite": sid, "rev": doc.get("rev"), "width": doc["width"], "height": doc["height"],
                         "frames": len(doc["frames"]), "tags": doc.get("tags") or []},
                        who, "Sprites", extra=extra or None)


def pack(doc, sheet):
    """The Sprite sheet tool's own format (tools/sprite-sheet/pack.py), so an edited sprite
    and a generated one come out alike: sheet.png with one action per row, manifest.json,
    one GIF per action and preview.gif. Each tag is an action (else one action, "all");
    an action's fps from its frames' mean length."""
    import importlib.util
    import io
    import tempfile
    from pathlib import Path

    import numpy as np
    from PIL import Image

    from .config import ROOT
    spec = importlib.util.spec_from_file_location("forge_sprite_pack", ROOT / "tools" / "sprite-sheet" / "pack.py")
    packer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(packer)
    w, h, frames = doc["width"], doc["height"], doc["frames"]
    strip = np.array(Image.open(io.BytesIO(sheet)).convert("RGBA"))
    cells = [strip[:, i * w:(i + 1) * w] for i in range(len(frames))]
    tags = [t for t in doc.get("tags") or [] if 0 <= int(t["from"]) <= int(t["to"]) < len(frames)]
    ranges = {}
    for t in tags or [{"name": "all", "from": 0, "to": len(frames) - 1}]:
        name = re.sub(r"[^a-z0-9_-]+", "-", str(t["name"]).lower()).strip("-") or "action"
        while name in ranges:
            name += "-2"
        ranges[name] = (int(t["from"]), int(t["to"]))
    fps_doc = int(doc.get("fps") or 8)
    actions, fps = {}, {}
    for name, (a, b) in ranges.items():
        actions[name] = cells[a:b + 1]
        ms = [int(f.get("ms") or round(1000 / fps_doc)) for f in frames[a:b + 1]]
        fps[name] = max(1, min(60, round(1000 / (sum(ms) / len(ms)))))
    palette = [tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in doc.get("palette") or []]
    with tempfile.TemporaryDirectory(prefix="forge-sprite-pack-") as tmp:
        names, _ = packer.write(Path(tmp), actions, fps, palette, {"source": "sprite-editor", "sprite": doc["id"],
                                                                 "name": doc["name"]})
        return {n: (Path(tmp) / n).read_bytes() for n in names}


def animated_webp(archive):
    """A ZIP of frames (frame-001.png ... and frames.json {"frames": [{"file", "ms"}], "scale"}),
    as the Sprite editor's "Frames (ZIP)" download makes it, into an animated WebP: lossless,
    looping, transparency kept, each frame its own length. Enlarged by whole pixels when
    `scale` (1-8) says so. Returns the WebP bytes."""
    import io
    import zipfile

    from PIL import Image

    if len(archive) > 64 * 1024 * 1024:
        raise ValueError("the frames are over 64 MB")
    try:
        z = zipfile.ZipFile(io.BytesIO(archive))
        spec = json.loads(z.read("frames.json"))
    except (zipfile.BadZipFile, KeyError, ValueError):
        raise ValueError("send the frames ZIP with its frames.json")
    listed = spec.get("frames") or []
    if not listed or len(listed) > MAX_FRAMES:
        raise ValueError(f"1 to {MAX_FRAMES} frames")
    scale = max(1, min(8, int(spec.get("scale") or 1)))
    pictures, lengths = [], []
    for f in listed:
        pic = Image.open(io.BytesIO(z.read(str(f["file"])))).convert("RGBA")
        if max(pic.size) > MAX_SIDE:
            raise ValueError(f"frames are at most {MAX_SIDE} px a side")
        if scale > 1:
            pic = pic.resize((pic.width * scale, pic.height * scale), Image.NEAREST)
        pictures.append(pic)
        lengths.append(max(10, int(f.get("ms") or 100)))
    out = io.BytesIO()
    pictures[0].save(out, "WEBP", save_all=True, append_images=pictures[1:], duration=lengths, loop=0,
                     lossless=True, quality=100, method=4, exact=True)
    return out.getvalue()
