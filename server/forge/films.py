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
           everything on the tracks below it, its opacity as the effect's strength;
           "sound": the sound track an effect with sound inputs listens to (none: all of them)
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
GIF_SECONDS = 30      # a longer film as a GIF would be hundreds of MB
GIF_FPS = 15
BLENDS = ("normal", "multiply", "screen", "overlay", "darken", "lighten", "color-dodge", "color-burn", "hard-light",
          "soft-light", "difference", "exclusion", "hue", "saturation", "color", "luminosity")   # as designs.py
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


MOD_SHAPES = ("pulse", "saw", "sine", "square")
MOD_BANDS = ("all", "low", "mid", "high")


def _check_mods(mods, what, audio_tracks):
    """Modulators on an effect (js/fx/mods.js): [{param, source: beat|sound, depth -1..1, ...}]."""
    if mods is None:
        return
    if not isinstance(mods, list) or len(mods) > 8:
        raise ValueError(f"{what}: mods is a list of at most 8 modulators")
    for m in mods:
        if not isinstance(m, dict) or not isinstance(m.get("param"), str) or len(m["param"]) > 80:
            raise ValueError(f"{what}: a modulator names the setting it moves (param)")
        _num(m.get("depth", 0.5), -1, 1, f"{what} modulator depth")
        if m.get("source") == "beat":
            if m.get("shape", "pulse") not in MOD_SHAPES:
                raise ValueError(f"{what}: a beat modulator's shape is one of {', '.join(MOD_SHAPES)}")
            _num(m.get("every", 1), 0.25, 8, f"{what} modulator repeat (beats)")
            _num(m.get("release", 0.5), 0.02, 8, f"{what} modulator release (beats)")
        elif m.get("source") == "sound":
            if m.get("track") not in audio_tracks:
                raise ValueError(f"{what}: a sound modulator follows one of the film's sound tracks (track id)")
            if m.get("band", "all") not in MOD_BANDS:
                raise ValueError(f"{what}: a sound modulator's band is one of {', '.join(MOD_BANDS)}")
        else:
            raise ValueError(f"{what}: a modulator's source is beat or sound")


def _check(doc):
    _num(doc.get("width", 1280), 16, 4096, "width")
    _num(doc.get("height", 720), 16, 4096, "height")
    _num(doc.get("fps", 30), 1, 60, "fps")
    _num(doc.get("length", 10), 0.1, 3600, "length")
    tracks = doc.get("tracks") or []
    if len(tracks) > MAX_TRACKS:
        raise ValueError(f"at most {MAX_TRACKS} tracks")
    clips = 0
    if doc.get("master"):
        _num(doc["master"].get("lufs", -14), -36, -6, "the loudness target (LUFS)")
    if doc.get("bpm") is not None:
        _num(doc["bpm"], 20, 300, "the tempo (bpm)")
        _num(doc.get("beat0", 0), 0, 3600, "the first beat (s)")
    if doc.get("gif") is not None:
        _num(doc["gif"], 64, 1920, "the GIF's width")
        if doc.get("length", 10) > GIF_SECONDS:
            raise ValueError(f"a GIF is for films up to {GIF_SECONDS} seconds: shorten the film or turn the GIF off")
    made_from = doc.get("design")
    if made_from is not None and not (isinstance(made_from, dict) and made_from.get("id") and made_from.get("page")):
        raise ValueError("design is {id, page, rev}: the design page this film was made from (design_film.py)")
    audio_tracks = {t.get("id") for t in tracks if t.get("kind") == "audio"}
    for t in tracks:
        kind = t.get("kind")
        if kind not in TYPES:
            raise ValueError("a track's kind is visual or audio")
        if t.get("duck"):
            if kind != "audio" or not any(u.get("id") == t["duck"].get("under") and u is not t and u.get("kind") == "audio" for u in tracks):
                raise ValueError("a sound track ducks under another sound track")
            _num(t["duck"].get("amount", 9), 0, 40, "a duck's amount (dB)")
            _num(t["duck"].get("threshold", 0.05), 0.001, 1, "a duck's threshold")
            _num(t["duck"].get("release", 0.25), 0.03, 3, "a duck's release (s)")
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
                _check_mods(c.get("mods"), what, audio_tracks)
                if c.get("sound") is not None and c["sound"] not in audio_tracks:
                    raise ValueError(f"{what}: sound is the id of the sound track an effect listens to")
            elif c["type"] != "text" and not SRC.match(str(c.get("src", ""))):
                raise ValueError(f"{what}: src is job:<job>/<file> or upload:<id>, not {c.get('src')!r}")
            if c["type"] == "text" and len(str(c.get("text", ""))) > 2000:
                raise ValueError(f"{what}: text is at most 2000 characters")
            if c.get("fit", "cover") not in FITS:
                raise ValueError(f"{what}: fit is one of {', '.join(FITS)}")
            if c.get("ease", "linear") not in EASES:
                raise ValueError(f"{what}: ease is one of {', '.join(EASES)}")
            if c.get("blend", "normal") not in BLENDS:
                raise ValueError(f"{what}: blend is one of {', '.join(BLENDS)}")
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
            panel = c.get("panel")
            if panel is not None:
                if c["type"] not in ("image", "video") or not isinstance(panel, dict):
                    raise ValueError(f"{what}: panel is {{x, y, w, h}} on a picture or video clip")
                for k in ("x", "y", "w", "h"):
                    _num(panel.get(k, 0), -4096, 4096, f"{what} panel {k}")
                _num(panel.get("border", 8), 0, 64, f"{what} panel border")
                _num(panel.get("pop", 0), 0, 2, f"{what} panel pop")
            box = c.get("box")
            if box is not None and (c["type"] != "text" or not isinstance(box, dict)):
                raise ValueError(f"{what}: box is {{colour, pad, radius}} on a text clip")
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
    out = {k: doc[k] for k in ("width", "height", "fps", "length", "background", "tracks", "master", "bpm", "beat0", "gif", "design") if k in doc} | {
        "id": fid, "name": (doc.get("name") or "Untitled film")[:80],
        "updated": round(time.time(), 3), "by": who, "rev": (stored or {}).get("rev", 0) + 1}
    if stored:   # the version this one replaces, kept (versions())
        _keep_version(stored)
    tmp = _path(fid).with_suffix(".tmp")
    tmp.write_text(json.dumps(out))
    tmp.replace(_path(fid))
    return out


# ---- versions: every saved film kept, so a change (a person's or an agent's) can be undone
# from any editor, and an earlier cut opened again --------------------------------------
HISTORY = STORE / "history"
MAX_VERSIONS = 200   # per film; the oldest go first


def _keep_version(doc):
    folder = HISTORY / doc["id"]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{int(doc.get('rev', 0)):06d}.json").write_text(json.dumps(doc))
    old = sorted(folder.glob("*.json"))
    for p in old[:-MAX_VERSIONS]:
        p.unlink()


def versions(fid):
    """The film's earlier saves, newest first: [{rev, by, updated, name, length, clips}]."""
    _path(fid)
    folder = HISTORY / fid
    out = []
    for p in sorted(folder.glob("*.json"), reverse=True) if folder.exists() else []:
        d = json.loads(p.read_text())
        out.append({"rev": d.get("rev"), "by": d.get("by"), "updated": d.get("updated"), "name": d.get("name"),
                    "length": d.get("length"), "clips": sum(len(t.get("clips") or []) for t in d.get("tracks") or [])})
    return out


def version(fid, rev):
    """One earlier save as it was (its own rev; save it back with the current base_rev to restore it)."""
    _path(fid)
    p = HISTORY / fid / f"{int(rev):06d}.json"
    return json.loads(p.read_text()) if p.exists() else None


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


def _sound_spans(doc):
    """Seconds where a sound clip plays on an unmuted sound track: [(from, to)], merged."""
    spans = sorted((c.get("at", 0), c.get("at", 0) + c.get("length", 0)) for t in doc.get("tracks") or []
                   if t.get("kind") == "audio" and not t.get("mute") for c in t.get("clips") or [])
    out = []
    for a, b in spans:
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


SQUASHED = 0.05   # part of a mix the limiter may turn down by over 3 dB (as js/audio/loudness.js)


def check_render(path, doc, limiter=None):
    """What a render should be, checked on the file with ffmpeg: its length and frame count,
    black stretches, two seconds or more of silence where a sound clip plays, and loudness against the film's
    target, and how hard the limiter worked (`limiter`: {db, share}, from the browser that mixed
    it). [{check, ok, said}]; a check ffmpeg cannot run is left out."""
    import re
    import subprocess
    from .renders import ffmpeg
    exe = ffmpeg()
    if not exe:
        return []
    fps, length = doc.get("fps", 30), doc.get("length", 10)
    spans = _sound_spans(doc)
    filters = ["-vf", "blackdetect=d=0.5:pix_th=0.08"]
    if spans:
        filters += ["-af", "silencedetect=n=-55dB:d=2,ebur128=peak=true"]
    run = subprocess.run([exe, "-hide_banner", "-nostats", "-i", str(path), *filters, "-f", "null", "-"],
                         capture_output=True, timeout=900)
    log = run.stderr.decode(errors="replace")
    out = []
    frames = [int(m) for m in re.findall(r"frame=\s*(\d+)", log)]
    dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log)
    if frames:
        want = round(length * fps)
        out.append({"check": "frames", "ok": abs(frames[-1] - want) <= 1,
                    "said": f"{frames[-1]} frames, {want} expected ({length} s at {fps} fps)"})
    elif dur:
        h, m, sec = dur.groups()
        got = int(h) * 3600 + int(m) * 60 + float(sec)
        out.append({"check": "length", "ok": abs(got - length) <= 2 / fps + 0.05, "said": f"{got:.2f} s, {length} s expected"})
    black = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log)]
    out.append({"check": "black", "ok": not black,
                "said": "no black stretches" if not black else "black: " + ", ".join(f"{a:.1f}-{b:.1f} s" for a, b in black[:6])})
    if spans:
        quiet = [(float(a), float(b)) for a, b in zip(re.findall(r"silence_start: ([\d.]+)", log), re.findall(r"silence_end: ([\d.]+)", log))]
        bad = [(a, b) for a, b in quiet if any(min(b, y) - max(a, x) >= 2 for x, y in spans)]   # pauses in speech are fine
        out.append({"check": "silence", "ok": not bad,
                    "said": "sound wherever a sound clip plays" if not bad else
                    "silent where a sound clip plays: " + ", ".join(f"{a:.1f}-{b:.1f} s" for a, b in bad[:6])})
        lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", log)
        peak = re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", log)
        if lufs:
            target = (doc.get("master") or {}).get("lufs")
            i = float(lufs[-1])
            p = float(peak[-1]) if peak and peak[-1] != "-inf" else None
            ok = (target is None or abs(i - target) <= 1 or (p is not None and p > -1.6)) and (p is None or p <= 0)
            said = f"{i:.1f} LUFS" + (f" (target {target})" if target else "") + (f", true peak {p:.1f} dBTP" if p is not None else "")
            out.append({"check": "loudness", "ok": ok, "said": said})
        if limiter:
            squashed = limiter["share"] > SQUASHED
            out.append({"check": "limiter", "ok": not squashed,
                        "said": f"peaks turned down by up to {limiter['db']:.1f} dB, by over 3 dB for {limiter['share'] * 100:.1f} % of the time"
                        + (": a lower loudness target would sound more open" if squashed else "")})
    return out


def subtitles(doc):
    """The film's caption tracks (a visual track with "captions": true, its text clips) as
    {"srt": text, "vtt": text}, or None when it has none."""
    cues = sorted((c["at"], c["at"] + c["length"], " ".join(str(c.get("text", "")).split()))
                  for t in doc.get("tracks") or [] if t.get("captions") and not t.get("hidden")
                  for c in t.get("clips") or [] if c.get("type") == "text" and str(c.get("text", "")).strip())
    if not cues:
        return None

    def stamp(sec, sep):
        ms = int(round(sec * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{sep}{ms % 1000:03d}"
    srt = "\n".join(f"{n}\n{stamp(a, ',')} --> {stamp(b, ',')}\n{text}\n" for n, (a, b, text) in enumerate(cues, 1))
    vtt = "WEBVTT\n\n" + "\n".join(f"{stamp(a, '.')} --> {stamp(b, '.')}\n{text}\n" for a, b, text in cues)
    return {"srt": srt, "vtt": vtt}


MAX_FRAMES = 48


def frame_times(doc, times=None, count=None):
    """The seconds to grab: `times` as given (inside the film), else `count` spread evenly
    (the middle of each equal part), else 12."""
    length = float(doc.get("length") or 10)
    if times:
        out = [round(min(max(0.0, float(t)), length), 3) for t in times][:MAX_FRAMES]
    else:
        n = int(min(MAX_FRAMES, max(1, count or 12)))
        out = [round((i + 0.5) * length / n, 3) for i in range(n)]
    return out


def keep_frames(fid, body, who):
    """Frames grabbed in the browser (js/film/frames.js: PNGs as base64 with their seconds,
    and a contact sheet) into the Gallery as one job (collection Films). {job, files}."""
    import base64
    from . import renders
    doc = get(fid)
    if not doc:
        raise ValueError("no such film")
    frames = body.get("frames") or []
    if not frames or len(frames) > MAX_FRAMES:
        raise ValueError(f"1 to {MAX_FRAMES} frames")
    name = renders.stem(doc["name"], "film")
    png = lambda b: base64.b64decode(b) if base64.b64decode(b[:12])[:4] == b"\x89PNG" else None  # noqa: E731
    extra = {}
    for f in frames:
        data = png(f["png"])
        if not data:
            raise ValueError("frames are PNG pictures")
        extra[f"{name}-{float(f['t']):07.2f}s.png".replace(" ", "")] = data
    sheet = png(body.get("sheet") or "")
    if not sheet:
        raise ValueError("a contact sheet (PNG) comes with the frames")
    times = [float(f["t"]) for f in frames]
    return renders.keep("video-editor", f"{doc['name']}: frames", f"{name}-contact-sheet.png", sheet, None, None,
                        {"film": fid, "rev": doc.get("rev"), "frames": times},
                        {"film": fid, "rev": doc.get("rev"), "frames": times, "sources": sources(doc)}, who, "Films", extra)


def _gif(path, width):
    """A looping GIF of a render, `width` pixels wide, with a palette made for its own moving
    colours. None when ffmpeg is missing."""
    import subprocess
    import tempfile
    from .renders import ffmpeg
    exe = ffmpeg()
    if not exe:
        return None
    look = (f"fps={GIF_FPS},scale={width}:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];"
            "[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle")
    with tempfile.TemporaryDirectory() as folder:
        out = f"{folder}/film.gif"
        run = subprocess.run([exe, "-y", "-loglevel", "error", "-i", str(path), "-filter_complex", look, "-loop", "0", out],
                             capture_output=True, timeout=600)
        if run.returncode:
            raise ValueError(f"the GIF could not be made: {run.stderr.decode(errors='replace')[-300:]}")
        with open(out, "rb") as f:
            return f.read()


def publish(fid, data, who, limiter=None):
    """A recording of a film (WebM bytes from the editor) into the Gallery as a finished
    job (renders.keep): the WebM, plus an H.264 MP4 copy so tools that take an MP4 can
    use it, and the caption tracks as SRT and VTT subtitles when it has any; checked
    first (check_render). The provenance names the film, its revision and every source it was cut from."""
    from . import renders
    doc = get(fid)
    if not doc:
        raise ValueError("no such film")
    if data[:4] != b"\x1a\x45\xdf\xa3":
        raise ValueError("a render is a WebM file")
    name = renders.stem(doc["name"], "film")
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".webm") as tmp:
        tmp.write(data)
        tmp.flush()
        checks = check_render(tmp.name, doc, limiter)
        gif = _gif(tmp.name, int(doc["gif"])) if doc.get("gif") else None
    kept = renders.keep("video-editor", doc["name"], f"{name}.webm", data,
                        ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-r", str(doc.get("fps", 30)),
                         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"], "mp4",
                        {"film": fid, "rev": doc.get("rev")},
                        {"film": fid, "rev": doc.get("rev"), "sources": sources(doc), "checks": checks}, who, "Films",
                        {f"{name}.{k}": v.encode() for k, v in (subtitles(doc) or {}).items()}
                        | ({f"{name}.gif": gif} if gif else {}))
    return {**kept, "checks": checks}
