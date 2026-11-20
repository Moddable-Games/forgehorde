"""Films: the Video editor's documents (Studio section), shared by the page and agents
through the REST API, like sprites and songs: a person and an agent open, change and
save the same film, and a save based on an older revision is refused (409).

One JSON file per film in data/films/<id>.json:
    {"id", "name", "width", "height", "fps", "length": seconds,
     "background": "#rrggbb",
     "tracks": [track, ...],              top to bottom; the top visual track is in front
     "updated", "by", "rev"}
A track:
    {"id", "name", "kind": "visual" | "audio", "hidden", "mute", "clips": [clip, ...]}
Every clip has "id", "type", "at" (second it starts) and "length" (seconds).
Visual clips ("image", "video", "text") also have
    "from": {"x", "y", "scale", "opacity", "rotate"}, "to": {same}, "ease",
    "fade_in", "fade_out" (seconds)
x and y are pixels from the frame's centre; the clip moves from `from` to `to` over its
length (a still picture panned and zoomed: parallax, Ken Burns, a title rising).
    "path" (optional): points in between, [{"t" (seconds into the clip), "x", "y", "scale",
           "opacity", "rotate", "ease"}] sorted by t; each stretch eases by the point it starts
           from ("ease" for the stretch from `from`) (js/film/doc.js points)
    image: "src", "fit": "cover" | "contain" | "none"
    video: "src", "fit", "offset" (seconds into the video), "loop", "rate"
    text:  "text", "font", "size", "weight", "colour", "align", "spacing", "shadow"
    effect: "plugin" (an ISF effect id, plugins/isf), "params" {input: value}; drawn over
           everything on the tracks below it, its opacity as the effect's strength
    transition: "plugin" (an ISF transition), "params": across a cut on the tracks below:
           the picture before the clip's middle into the picture after it (no movement)
    effect and transition clips may animate their settings with "keys":
           [{"t" (seconds into the clip), "params" {input: value}, "ease"}], sorted by t;
           numbers, colours and points move from key to key along the first key's ease
           (linear, in, out, in-out, or hold: jump at the next key), on/off and choices
           switch at the next key; params holds whatever no key sets (js/fx/keys.js)
Audio clips ("audio") have "src", "offset", "gain", "fade_in", "fade_out".
src is "job:<job id>/<file>" (a tool's output, layers and parts included) or
"upload:<id>".
"""
import json
import re
import time
import uuid

from .config import DATA

STORE = DATA / "films"
STORE.mkdir(parents=True, exist_ok=True)
ID = re.compile(r"^[a-z0-9-]{4,40}$")
SRC = re.compile(r"^(job:[0-9]{8}-[0-9]{6}-[0-9a-f]{6}/(?!.*\.\.)[A-Za-z0-9._/-]+"
                 r"|upload:[0-9a-f]{32}\.(png|jpg|webp|gif|wav|mp3|flac|ogg|mp4|webm))$")
TYPES = {"visual": ("image", "video", "text", "effect", "transition"), "audio": ("audio",)}
MAX_KEYS = 64
KEY_EASES = ("linear", "in", "out", "in-out", "hold")
PLUGIN = re.compile(r"^[A-Za-z0-9 _.+()-]{1,80}/[A-Za-z0-9 _.+()-]{1,80}$")
FITS = ("cover", "contain", "none")
EASES = ("linear", "in", "out", "in-out")
MAX_TRACKS = 32
MAX_CLIPS = 2000


def _path(fid):
    if not ID.match(fid or ""):
        raise ValueError("bad film id")
    return STORE / f"{fid}.json"


def listing():
    """Every film, newest first, without its tracks."""
    out = []
    for p in STORE.glob("*.json"):
        d = json.loads(p.read_text())
        out.append({k: d.get(k) for k in ("id", "name", "width", "height", "length", "updated", "by", "rev")}
                   | {"tracks": len(d.get("tracks", []))})
    return sorted(out, key=lambda d: -(d["updated"] or 0))


def get(fid):
    p = _path(fid)
    return json.loads(p.read_text()) if p.exists() else None


def _num(v, lo, hi, what):
    v = float(v)
    if not lo <= v <= hi:
        raise ValueError(f"{what} is {lo} to {hi}")
    return v


def _move(m, what):
    for k, lo, hi in (("x", -1e4, 1e4), ("y", -1e4, 1e4), ("scale", 0.01, 50), ("opacity", 0, 1), ("rotate", -3600, 3600)):
        if k in (m or {}):
            _num(m[k], lo, hi, f"{what} {k}")


def _check(doc):
    _num(doc.get("width", 1280), 16, 4096, "width")
    _num(doc.get("height", 720), 16, 4096, "height")
    _num(doc.get("fps", 30), 1, 60, "fps")
    _num(doc.get("length", 10), 0.1, 3600, "length")
    tracks = doc.get("tracks") or []
    if len(tracks) > MAX_TRACKS:
        raise ValueError(f"at most {MAX_TRACKS} tracks")
    clips = 0
    for t in tracks:
        kind = t.get("kind")
        if kind not in TYPES:
            raise ValueError("a track's kind is visual or audio")
        for c in t.get("clips") or []:
            what = f"clip {c.get('id')!r}"
            if c.get("type") not in TYPES[kind]:
                raise ValueError(f"{what}: a {kind} track holds {', '.join(TYPES[kind])} clips")
            _num(c.get("at", 0), 0, 3600, f"{what} start")
            _num(c.get("length", 1), 0.01, 3600, f"{what} length")
            if c["type"] in ("effect", "transition"):
                if not PLUGIN.match(str(c.get("plugin", ""))):
                    raise ValueError(f"{what}: plugin is an ISF effect id like forgehorde/Rain (GET /api/plugins/isf)")
                if not isinstance(c.get("params", {}), dict) or len(json.dumps(c.get("params", {}))) > 4000:
                    raise ValueError(f"{what}: params is an object of the effect's inputs")
                keys = c.get("keys")
                if keys is not None:
                    if not isinstance(keys, list) or len(keys) > MAX_KEYS:
                        raise ValueError(f"{what}: keys is a list of at most {MAX_KEYS} keyframes")
                    last = -1
                    for k in keys:
                        if not isinstance(k, dict) or not isinstance(k.get("params", {}), dict) \
                                or len(json.dumps(k.get("params", {}))) > 4000:
                            raise ValueError(f"{what}: a key is {{t, params, ease}} with params an object of the effect's inputs")
                        _num(k.get("t", 0), 0, 3600, f"{what} key time")
                        if k["t"] < last:
                            raise ValueError(f"{what}: keys are sorted by time")
                        last = k["t"]
                        if k.get("ease", "linear") not in KEY_EASES:
                            raise ValueError(f"{what}: a key's ease is one of {', '.join(KEY_EASES)}")
            elif c["type"] != "text" and not SRC.match(str(c.get("src", ""))):
                raise ValueError(f"{what}: src is job:<job>/<file> or upload:<id>, not {c.get('src')!r}")
            if c["type"] == "text" and len(str(c.get("text", ""))) > 2000:
                raise ValueError(f"{what}: text is at most 2000 characters")
            if c.get("fit", "cover") not in FITS:
                raise ValueError(f"{what}: fit is one of {', '.join(FITS)}")
            if c.get("ease", "linear") not in EASES:
                raise ValueError(f"{what}: ease is one of {', '.join(EASES)}")
            _move(c.get("from"), f"{what} from")
            _move(c.get("to"), f"{what} to")
            path = c.get("path")
            if path is not None:
                if not isinstance(path, list) or len(path) > MAX_KEYS:
                    raise ValueError(f"{what}: path is a list of at most {MAX_KEYS} points")
                last = 0
                for q in path:
                    if not isinstance(q, dict):
                        raise ValueError(f"{what}: a path point is {{t, x, y, scale, opacity, rotate, ease}}")
                    _num(q.get("t", 0), 0, 3600, f"{what} path point time")
                    if not 0 < q["t"] < float(c.get("length", 1)):
                        raise ValueError(f"{what}: a path point's t is after 0 and before the clip's length (its start and end are from and to)")
                    if q["t"] < last:
                        raise ValueError(f"{what}: path points are sorted by time")
                    last = q["t"]
                    _move(q, f"{what} path point")
                    if q.get("ease", "linear") not in EASES:
                        raise ValueError(f"{what}: a path point's ease is one of {', '.join(EASES)}")
            _num(c.get("gain", 1), 0, 4, f"{what} gain")
        clips += len(t.get("clips") or [])
    if clips > MAX_CLIPS:
        raise ValueError(f"at most {MAX_CLIPS} clips")


def save(doc, who, base_rev=None):
    """Create (no id) or replace a film. base_rev: the rev the change was made on; an
    older one than stored raises Conflict with the stored film."""
    _check(doc)
    fid = doc.get("id") or uuid.uuid4().hex[:12]
    stored = get(fid) if doc.get("id") else None
    if stored and base_rev is not None and int(base_rev) != stored.get("rev", 0):
        raise Conflict(stored)
    out = {k: doc[k] for k in ("width", "height", "fps", "length", "background", "tracks") if k in doc} | {
        "id": fid, "name": (doc.get("name") or "Untitled film")[:80],
        "updated": round(time.time(), 3), "by": who, "rev": (stored or {}).get("rev", 0) + 1}
    tmp = _path(fid).with_suffix(".tmp")
    tmp.write_text(json.dumps(out))
    tmp.replace(_path(fid))
    return out


def delete(fid):
    p = _path(fid)
    if p.exists():
        p.unlink()
        return True
    return False


class Conflict(Exception):
    def __init__(self, stored):
        super().__init__("changed since you opened it")
        self.stored = stored


def sources(doc):
    """Every sound, picture and video a film uses (its src values), in order."""
    seen = []
    for t in doc.get("tracks") or []:
        for c in t.get("clips") or []:
            if c.get("src") and c["src"] not in seen:
                seen.append(c["src"])
    return seen


def publish(fid, data, who):
    """A recording of a film (WebM bytes from the editor) into the Gallery as a finished
    job (renders.keep): the WebM, plus an H.264 MP4 copy so tools that take an MP4 can
    use it. The provenance names the film, its revision and every source it was cut from."""
    from . import renders
    doc = get(fid)
    if not doc:
        raise ValueError("no such film")
    if data[:4] != b"\x1a\x45\xdf\xa3":
        raise ValueError("a render is a WebM file")
    name = renders.stem(doc["name"], "film")
    return renders.keep("video-editor", doc["name"], f"{name}.webm", data,
                        ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-r", str(doc.get("fps", 30)),
                         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"], "mp4",
                        {"film": fid, "rev": doc.get("rev")},
                        {"film": fid, "rev": doc.get("rev"), "sources": sources(doc)}, who, "Films")
