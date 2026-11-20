"""Songs: the Audio editor's documents (Studio section), shared by the page and agents
through the REST API, like sprites: a person and an agent open, change and save the
same song, and a save based on an older revision is refused (409).

One JSON file per song in data/songs/<id>.json:
    {"id", "name", "bpm", "bars", "loop": [start beat, end beat] or null,
     "tracks": [track, ...],                    top to bottom
     "updated": unix seconds, "by": who saved last, "rev": save count}
A track:
    {"id", "name", "kind": "audio" | "notes", "gain": 0..2, "pan": -1..1, "mute", "solo",
     "clips": [{"id", "src", "at", "offset", "length"}],          audio tracks
     "synth": {"wave", "attack", "release", "cutoff"},             notes tracks
     "sampler": {"keys": {"<midi pitch>": src}, "src", "base", "amp",  notes tracks played
                 "loop", "oneshot"}                                 by samples (optional)
     "notes": [{"t", "d", "p", "v", "pan"?, "full"?}]},            notes tracks
     "effects": [effect, ...], "effectsOn": bool,                  see lmms_effects.py
     "automation": {"gain"|"pan"|"fx:<effect id>:<setting>"|"wam:<param id>": {"points": [{"t", "v", "c"}]}},
                    c: step, linear, smooth; effect settings move live (js/audio/effects.js), a WAM
                    instrument's settings are played into its render
     "chord": {"type", "range"}, "arp": {...},                    LMMS's chord and arpeggio
     "stem": {"src", "basis", "on"},                               LMMS's (or a WAM's) render of the track
     "wam": {"plugin", "state", "label"},                         a WAM instrument plays it (plugins/wam):
                                                                   its recorded keys are the sampler's
     "lmms": {...}}                                                where it came from in LMMS
 "lmms": {"project", "file", "timesig", "master"}: the song came from LMMS (lmms_import.py)
Audio clip: src is "job:<job id>/<file>" (a tool's output) or "upload:<id>", or null with
"orig" naming a sample not found yet; at is the beat it starts on; offset and length are
seconds into the sound and of it.
Note: t and d in beats, p a MIDI pitch (60 = C4), v 0..2 (1 = LMMS's 100 %), full: a beat
step that plays its whole sound.
"""
import json
import re
import time
import uuid

from .config import DATA

STORE = DATA / "songs"
STORE.mkdir(parents=True, exist_ok=True)
ID = re.compile(r"^[a-z0-9-]{4,40}$")
SRC = re.compile(r"^(job:[0-9]{8}-[0-9]{6}-[0-9a-f]{6}/(?!.*\.\.)[A-Za-z0-9._/-]+|upload:[0-9a-f]{32}\.(wav|mp3|flac|ogg))$")
WAVES = ("sine", "triangle", "square", "sawtooth")
MAX_TRACKS = 64
WAM_ID = re.compile(r"^[a-z0-9-]{1,40}$")
MAX_EFFECTS = 16
MAX_POINTS = 4000
LANE_KEY = re.compile(r"^(fx:[A-Za-z0-9_-]{1,40}:[A-Za-z0-9_-]{1,40}|wam:[^\s]{1,80})$")
EFFECT_TYPES = ("reverbsc", "delay", "flanger", "amplifier", "bassbooster", "dualfilter", "eq",
                "chorus", "compressor", "distortion", "lmms")
MAX_NOTES = 20000


def _path(sid):
    if not ID.match(sid or ""):
        raise ValueError("bad song id")
    return STORE / f"{sid}.json"


def listing():
    """Every song, newest first, without its tracks."""
    out = []
    for p in STORE.glob("*.json"):
        d = json.loads(p.read_text())
        out.append({k: d.get(k) for k in ("id", "name", "bpm", "bars", "updated", "by", "rev")}
                   | {"tracks": len(d.get("tracks", []))})
    return sorted(out, key=lambda d: -(d["updated"] or 0))


def get(sid):
    p = _path(sid)
    return json.loads(p.read_text()) if p.exists() else None


def _num(v, lo, hi, what):
    v = float(v)
    if not lo <= v <= hi:
        raise ValueError(f"{what} is {lo} to {hi}")
    return v


def _check(doc):
    _num(doc.get("bpm", 120), 20, 300, "bpm")
    _num(doc.get("bars", 16), 1, 1024, "bars")
    tracks = doc.get("tracks") or []
    if len(tracks) > MAX_TRACKS:
        raise ValueError(f"at most {MAX_TRACKS} tracks")
    notes = 0
    for t in tracks:
        if t.get("kind") not in ("audio", "notes"):
            raise ValueError("a track's kind is audio or notes")
        _num(t.get("gain", 1), 0, 2, "gain")
        _num(t.get("pan", 0), -1, 1, "pan")
        for c in t.get("clips") or []:
            if c.get("src") is None and c.get("orig"):
                pass
            elif not SRC.match(str(c.get("src", ""))):
                raise ValueError(f"a clip's src is job:<job>/<file> or upload:<id>, not {c.get('src')!r}")
            _num(c.get("at", 0), 0, 1e5, "a clip's start beat")
            _num(c.get("offset", 0), 0, 1e5, "a clip's offset")
            _num(c.get("length", 1), 0.01, 1e5, "a clip's length")
        if t.get("synth") and t["synth"].get("wave", "sawtooth") not in WAVES:
            raise ValueError(f"a synth wave is one of {', '.join(WAVES)}")
        sampler = t.get("sampler") or {}
        for src in [sampler.get("src"), *(sampler.get("keys") or {}).values()]:
            if src is not None and not SRC.match(str(src)):
                raise ValueError(f"a sampler's sound is job:<job>/<file> or upload:<id>, not {src!r}")
        for k in sampler.get("keys") or {}:
            _num(k, 0, 127, "a sampler key")
        for n in t.get("notes") or []:
            _num(n["t"], 0, 1e5, "a note's beat")
            _num(n["d"], 1 / 64, 1e4, "a note's length")
            _num(n["p"], 0, 127, "a note's pitch")
            _num(n.get("v", 0.8), 0, 2, "a note's velocity")
            _num(n.get("pan", 0), -1, 1, "a note's pan")
        notes += len(t.get("notes") or [])
        effects = t.get("effects") or []
        if len(effects) > MAX_EFFECTS:
            raise ValueError(f"at most {MAX_EFFECTS} effects on a track")
        for fx in effects:
            if fx.get("type") not in EFFECT_TYPES:
                raise ValueError(f"an effect's type is one of {', '.join(EFFECT_TYPES)}")
            _num(fx.get("wet", 1), -1, 1, "an effect's wet/dry")
            for k, v in (fx.get("params") or {}).items():
                _num(v, -1e6, 1e6, f"effect setting {k}")
        for param, lane in (t.get("automation") or {}).items():
            if param not in ("gain", "pan") and not LANE_KEY.match(str(param)):
                raise ValueError("automation moves gain, pan, an effect's setting (fx:<effect id>:<setting>) or a WAM setting (wam:<id>)")
            pts = lane.get("points") or []
            if len(pts) > MAX_POINTS:
                raise ValueError(f"at most {MAX_POINTS} automation points per lane")
            for pt in pts:
                _num(pt["t"], 0, 1e5, "an automation point's beat")
                lo, hi = {"gain": (0, 2), "pan": (-1, 1)}.get(param, (-1e6, 1e6))
                _num(pt["v"], lo, hi, f"a {param} point")
                if pt.get("c", "linear") not in ("step", "linear", "smooth"):
                    raise ValueError("an automation point's curve is step, linear or smooth")
        w = t.get("wam")
        if w is not None:
            if not isinstance(w, dict) or not WAM_ID.match(str(w.get("plugin", ""))):
                raise ValueError("a track's wam names a plug-in by its id (GET /api/plugins/wam)")
            if len(json.dumps(w.get("state") or {})) > 20000 or len(str(w.get("label", ""))) > 200:
                raise ValueError("a track's wam state is at most 20,000 characters")
        stem = t.get("stem")
        if stem and stem.get("src") is not None and not SRC.match(str(stem["src"])):
            raise ValueError("a stem's src is job:<job>/<file> or upload:<id>")
    if notes > MAX_NOTES:
        raise ValueError(f"at most {MAX_NOTES} notes")


def save(doc, who, base_rev=None):
    """Create (no id) or replace a song. base_rev: the rev the change was made on; an
    older one than stored raises Conflict with the stored song."""
    _check(doc)
    sid = doc.get("id") or uuid.uuid4().hex[:12]
    stored = get(sid) if doc.get("id") else None
    if stored and base_rev is not None and int(base_rev) != stored.get("rev", 0):
        raise Conflict(stored)
    out = {k: doc[k] for k in ("bpm", "bars", "loop", "tracks", "lmms") if k in doc} | {
        "id": sid, "name": (doc.get("name") or "Untitled song")[:80],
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


class Conflict(Exception):
    def __init__(self, stored):
        super().__init__("changed since you opened it")
        self.stored = stored


def notes_for(src):
    """The notes found in a sound by the audio notes tool (its newest finished run on
    exactly this sound), as {"job", "notes": [{"start", "end", "pitch", "velocity"}]} in
    seconds, or None when the sound has not been turned into notes yet."""
    from .jobs import JOBS, output_path
    if not SRC.match(src or ""):
        raise ValueError("bad sound reference")
    best = None
    for p in JOBS.glob("*.json"):
        job = json.loads(p.read_text())
        params = job.get("params") or {}
        if params.get("tool") == "audio-notes" and job.get("status") == "done" and (params.get("inputs") or {}).get("audio") == src:
            if not best or (job.get("finished") or 0) > (best.get("finished") or 0):
                best = job
    path = best and output_path(best["id"], "notes.json")
    if not path:
        return None
    return {"job": best["id"], "notes": [{k: n[k] for k in ("start", "end", "pitch", "velocity")}
                                         for n in json.loads(path.read_text())]}


def sources(doc):
    """Every sound a song uses: clips and sampler samples, in order."""
    seen = []
    for t in doc.get("tracks") or []:
        sm = t.get("sampler") or {}
        for src in [*(c.get("src") for c in t.get("clips") or []), sm.get("src"), *(sm.get("keys") or {}).values()]:
            if src and src not in seen:
                seen.append(src)
    return seen


def publish(sid, data, who):
    """A song's mix (WAV bytes rendered in the editor) into the Gallery as a finished job
    (renders.keep): the WAV plus an MP3 copy (192 kbps)."""
    from . import renders
    doc = get(sid)
    if not doc:
        raise ValueError("no such song")
    if not (data[:4] == b"RIFF" and data[8:12] == b"WAVE"):
        raise ValueError("a mix is a WAV file")
    name = renders.stem(doc["name"], "song")
    return renders.keep("audio-editor", doc["name"], f"{name}.wav", data, ["-b:a", "192k"], "mp3",
                        {"song": sid, "rev": doc.get("rev")},
                        {"song": sid, "rev": doc.get("rev"), "sources": sources(doc)}, who, "Songs")
