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
    image: "src", "fit": "cover" | "contain" | "none"
    video: "src", "fit", "offset" (seconds into the video), "loop", "rate"
    text:  "text", "font", "size", "weight", "colour", "align", "spacing", "shadow"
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
TYPES = {"visual": ("image", "video", "text"), "audio": ("audio",)}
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
            if c["type"] != "text" and not SRC.match(str(c.get("src", ""))):
                raise ValueError(f"{what}: src is job:<job>/<file> or upload:<id>, not {c.get('src')!r}")
            if c["type"] == "text" and len(str(c.get("text", ""))) > 2000:
                raise ValueError(f"{what}: text is at most 2000 characters")
            if c.get("fit", "cover") not in FITS:
                raise ValueError(f"{what}: fit is one of {', '.join(FITS)}")
            if c.get("ease", "linear") not in EASES:
                raise ValueError(f"{what}: ease is one of {', '.join(EASES)}")
            _move(c.get("from"), f"{what} from")
            _move(c.get("to"), f"{what} to")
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
    """A render of a film (WebM bytes from the editor) into the Gallery as a finished job
    of its own: film.webm, plus film.mp4 (H.264, through ffmpeg when it is installed) so
    tools that take an MP4 can use it. The provenance names the film, its revision and
    every source it was cut from, so the chain back to each tool run stays readable."""
    import shutil
    import subprocess
    from .config import VERSION
    from .jobs import JOBS, OUTPUTS
    doc = get(fid)
    if not doc:
        raise ValueError("no such film")
    if data[:4] != b"\x1a\x45\xdf\xa3":
        raise ValueError("a render is a WebM file")
    now = time.time()
    job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    outdir = OUTPUTS / job_id
    outdir.mkdir(parents=True)
    stem = re.sub(r"[^A-Za-z0-9-]+", "-", doc["name"]).strip("-").lower()[:40] or "film"
    files = [f"{stem}.webm"]
    (outdir / files[0]).write_bytes(data)
    ffmpeg = shutil.which("ffmpeg") or next((p for p in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg")
                                             if __import__("os").path.exists(p)), None)
    if ffmpeg:
        mp4 = outdir / f"{stem}.mp4"
        done = subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(outdir / files[0]),
                               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-r", str(doc.get("fps", 30)),
                               "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(mp4)],
                              capture_output=True, timeout=600)
        if done.returncode == 0:
            files.insert(0, mp4.name)
    inputs = {"film": fid, "rev": doc.get("rev")}
    job = {"id": job_id, "kind": "tool", "lane": "light",
           "params": {"tool": "video-editor", "inputs": inputs, "collection": "Films", "label": doc["name"]},
           "who": who, "status": "done", "queued": now, "started": now, "finished": time.time(),
           "result": {"files": files, "data": {"film": fid, "rev": doc.get("rev"), "sources": sources(doc)}},
           "error": None, "log": [f"rendered in the Video editor from film {fid} rev {doc.get('rev')}"]}
    (JOBS / f"{job_id}.json").write_text(json.dumps(job, indent=1))
    base = {"made_by": f"ForgeHorde {VERSION}", "job": job_id, "who": who,
            "made_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": "video-editor", "tool_name": "Video editor",
            "inputs": inputs, "result": job["result"]["data"], "collection": "Films", "label": doc["name"],
            "licence": "Cut from the sources listed in result.sources; each carries its own provenance."}
    for name in files:
        (outdir / f"{name}.provenance.json").write_text(json.dumps(base | {"file": name}, indent=1))
    return {"job": job_id, "files": files}
