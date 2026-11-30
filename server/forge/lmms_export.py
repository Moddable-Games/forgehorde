"""Audio editor songs out to LMMS: a project LMMS opens, plays and saves, so a song can go
back and forth between the two.

A song imported from LMMS is written over its original project (stored on import,
lmms.project_key), changing only what was changed here:
  - each track's volume, pan, mute, solo and effects (unchanged LADSPA plugins go back
    as they came; lmms_effects.py)
  - notes, when they changed (fingerprint lmms.sig): a song track gets one pattern with
    them; a beat/bassline instrument leaves the beat editor for a song track of its own
  - the sample player's settings, chord and arpeggio, when they changed
  - volume and pan automation, when it changed: the old patterns stop moving that knob and
    a new automation track carries the edited points
  - tracks deleted here are taken out; new tracks are added: a sampler as LMMS's sample
    player (AudioFileProcessor), a synth as TripleOscillator, an audio track as a sample track
Everything else in the project (instruments only LMMS plays, other automation, the FX
mixer, controllers) stays as it was. A song made here gets a new project.

Samples: a sample still where it was found keeps its name; others are written with their
full path, copied next to the project when it is saved into a folder.
"""
import copy
import hashlib
import json
import shutil
import subprocess
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

from . import lmms, lmms_effects, lmms_import, uploads
from .jobs import output_path

WAVES = {"sine": "0", "triangle": "1", "sawtooth": "2", "square": "3"}


def _sample_file(src):
    """The file on this machine behind a song sound reference."""
    if not src:
        return None
    if src.startswith("upload:"):
        p = uploads.UPLOADS / src[7:]
        return p if uploads.ID.match(src[7:]) and p.exists() else None
    if src.startswith("job:"):
        job, _, name = src[4:].partition("/")
        return output_path(job, name)
    return None


class Writer:
    """One export: the project XML, the files it needs, and what could not go across."""

    def __init__(self, song, folder=None):
        self.song = song
        self.folder = Path(folder) if folder else None        # set: samples are copied beside the project
        self.samples_dir = None
        self.warnings = []
        self.copied = {}
        self.next_id = 9_000_000 + int(time.time()) % 900_000

    def new_id(self):
        self.next_id += 1
        return str(self.next_id)

    # ---- samples ------------------------------------------------------------------------

    def samples(self):
        if self.samples_dir is None:
            self.samples_dir = self.folder / f"{_safe(self.song.get('name'))} samples"
            self.samples_dir.mkdir(exist_ok=True)
        return self.samples_dir

    def sample_ref(self, orig, path, src, label):
        """What an LMMS project should name a sample: its original name while LMMS still
        finds it there, else a full path (a copy beside the project when saving to a folder)."""
        if orig and lmms.find_sample(orig) and (not path or str(lmms.find_sample(orig)) == path):
            return orig
        if path and Path(path).exists() and not self.folder:
            return path
        f = Path(path) if path and Path(path).exists() else _sample_file(src)
        if not f:
            self.warnings.append(f"{label}: its sample was not found, so LMMS will not play it")
            return orig or ""
        if not self.folder:
            return str(f)
        if str(f) not in self.copied:
            self.samples()
            name = Path(orig).name if orig and Path(orig).suffix == f.suffix else f.name
            dest = self.samples_dir / name
            n = 2
            while dest.exists() and dest.stat().st_size != f.stat().st_size:
                dest = self.samples_dir / f"{Path(name).stem}-{n}{f.suffix}"
                n += 1
            if not dest.exists():
                shutil.copy2(f, dest)
            self.copied[str(f)] = str(dest)
        return self.copied[str(f)]

    def trimmed(self, clip, label):
        """A clip that starts partway into its sound: LMMS 1.2 sample clips cannot, so the
        sound is cut to the clip (ffmpeg) and that file is used."""
        f = Path(clip["path"]) if clip.get("path") and Path(clip["path"]).exists() else _sample_file(clip.get("src"))
        if not f:
            return None
        from .renders import ffmpeg
        out_dir = self.samples() if self.folder else lmms.PROJECTS
        key = hashlib.sha1(f"{f}:{clip['offset']}:{clip['length']}".encode()).hexdigest()[:12]
        dest = Path(out_dir) / f"{f.stem}-cut-{key}.wav"
        if not dest.exists():
            done = subprocess.run([ffmpeg() or "ffmpeg", "-y", "-loglevel", "error", "-ss", str(clip["offset"]), "-t",
                                   str(clip["length"]), "-i", str(f), str(dest)], capture_output=True)
            if done.returncode:
                self.warnings.append(f"{label}: a clip could not be cut to its start")
                return None
        return str(dest)


def _safe(name):
    return "".join(c if c.isalnum() or c in " -_" else "-" for c in (name or "song")).strip()[:60] or "song"


# ---- writing the project ------------------------------------------------------------------

def _knob(el, name, value):
    """Set an LMMS setting: the child element's value when it has one (automated), else the attribute."""
    child = el.find(name)
    if child is not None:
        child.set("value", _f(value))
    else:
        el.set(name, _f(value))


def _f(v):
    return f"{float(v):.6g}"


def _notes_pattern(notes, name, pos=0):
    pat = ET.Element("pattern", {"pos": str(pos), "muted": "0", "steps": "16", "type": "1", "name": name})
    for n in sorted(notes, key=lambda n: (n["t"], n["p"])):
        ET.SubElement(pat, "note", {
            "pos": str(round(n["t"] * lmms.TICKS) - pos), "len": "-192" if n.get("full") else str(max(1, round(n["d"] * lmms.TICKS))),
            "key": str(int(n["p"]) - 12), "vol": _f(min(200, n.get("v", 0.8) * 100)), "pan": _f(round(n.get("pan", 0) * 100))})
    return pat


def _chord_arp(it, t):
    ch = it.find("chordcreator")
    if ch is None:
        ch = ET.SubElement(it, "chordcreator")
    c = t.get("chord")
    ch.set("chord-enabled", "1" if c else "0")
    if c:
        ch.set("chord", str(c["type"]))
        ch.set("chordrange", str(c.get("range", 1)))
    ar = it.find("arpeggiator")
    if ar is None:
        ar = ET.SubElement(it, "arpeggiator")
    a = t.get("arp")
    ar.set("arp-enabled", "1" if a else "0")
    if a:
        for attr, key, default in (("arp", "type", 0), ("arprange", "range", 1), ("arptime", "time", 200), ("arpgate", "gate", 100),
                                   ("arpdir", "dir", 0), ("arpcycle", "cycle", 0), ("arpmode", "mode", 0),
                                   ("arptime_syncmode", "sync", 0), ("arptime_numerator", "num", 4), ("arptime_denominator", "den", 4)):
            _knob(ar, attr, a.get(key, default))


def _afp(w, inst, t):
    """The sample player's settings from the track's sampler."""
    sm = t["sampler"]
    afp = inst.find("audiofileprocessor")
    if afp is None:
        afp = ET.SubElement(inst, "audiofileprocessor")
    afp.set("src", w.sample_ref(sm.get("orig"), sm.get("path"), sm.get("src"), t["name"]))
    for attr, key, default, scale in (("amp", "amp", 1, 100), ("sframe", "start", 0, 1), ("eframe", "end", 1, 1),
                                      ("lframe", "lstart", 0, 1), ("looped", "loop", 0, 1)):
        _knob(afp, attr, float(sm.get(key, default)) * scale)
    afp.set("reversed", "1" if sm.get("reverse") else "0")


def _envelope(it, env, filt):
    ed = it.find("eldata")
    if ed is None:
        ed = ET.SubElement(it, "eldata", {"fres": "0.5", "ftype": "0", "fcut": "14000", "fwet": "0"})
    if filt is not None:
        _knob(ed, "fwet", 1 if filt else 0)
        if filt:
            _knob(ed, "ftype", filt["type"])
            _knob(ed, "fcut", filt["cut"])
            _knob(ed, "fres", filt["res"])
    el = ed.find("elvol")
    if el is None:
        el = ET.SubElement(ed, "elvol", {"lshp": "0", "x100": "0", "ctlenvamt": "0", "lpdel": "0", "latt": "0", "lspd": "0.1",
                                         "lamt": "0", "syncmode": "0", "userwavefile": ""})
    env = env or {"amt": 0}
    for attr, key, default in (("pdel", "pdel", 0), ("att", "att", 0), ("hold", "hold", 0.5), ("dec", "dec", 0.5),
                               ("sustain", "sus", 0.5), ("rel", "rel", 0.1), ("amt", "amt", 0)):
        _knob(el, attr, env.get(key, default))


def _new_instrument(w, t):
    """An <instrumenttrack> for a notes track made here: a sample player for a sampler,
    TripleOscillator (one oscillator, filter and envelope like the editor's synth) otherwise."""
    it = ET.Element("instrumenttrack", {"vol": "100", "pan": "0", "pitch": "0", "basenote": "57", "fxch": "0",
                                        "pitchrange": "1", "usemasterpitch": "1"})
    inst = ET.SubElement(it, "instrument")
    sm = t.get("sampler") or {}
    if sm.get("src") and not sm.get("baked") and not sm.get("off"):
        inst.set("name", "audiofileprocessor")
        it.set("basenote", str(int(sm.get("base", 69)) - 12))
        _afp(w, inst, t)
        _envelope(it, sm.get("env"), sm.get("filter"))
    else:
        if sm.get("keys") and not sm.get("off"):
            w.warnings.append(f"{t['name']}: an instrument only LMMS had cannot be rebuilt here; it plays on TripleOscillator")
        s = t.get("synth") or {}
        inst.set("name", "tripleoscillator")
        osc = ET.SubElement(inst, "tripleoscillator")
        for i in range(3):
            osc.set(f"vol{i}", "100" if i == 0 else "0")
            osc.set(f"wavetype{i}", WAVES.get(s.get("wave", "sawtooth"), "2"))
            for k, v in (("pan", "0"), ("coarse", "0"), ("finel", "0"), ("finer", "0"), ("phoffset", "0"), ("stphdetun", "0")):
                osc.set(f"{k}{i}", v)
            osc.set(f"modalgo{i + 1}", "2")
            osc.set(f"userwavefile{i}", "")
        rt = lambda sec: (max(0.0, sec) / 5) ** 0.5   # noqa: E731  LMMS stage time is 5 s x knob squared
        _envelope(it, {"amt": 1, "att": rt(s.get("attack", 0.01)), "hold": 0, "dec": 0, "sus": 1, "rel": rt(s.get("release", 0.25))},
                  {"type": 0, "cut": s.get("cutoff", 3200), "res": 0.5})
    return it


def _track_el(t, it_or_st, kind):
    tr = ET.Element("track", {"type": kind, "name": t["name"], "muted": "1" if t.get("mute") else "0", "solo": "1" if t.get("solo") else "0"})
    tr.append(it_or_st)
    return tr


def _blank_project(song):
    root = ET.Element("lmms-project", {"version": "1.0", "type": "song", "creator": "LMMS", "creatorversion": "1.2.2"})
    ET.SubElement(root, "head", {"bpm": _f(song.get("bpm", 120)), "mastervol": "100", "masterpitch": "0",
                                 "timesig_numerator": "4", "timesig_denominator": "4"})
    ET.SubElement(ET.SubElement(root, "song"), "trackcontainer", {"type": "song"})
    return root


def _replace_fx(w, holder, t):
    old = holder.find("fxchain")
    chain = lmms_effects.chain_to_lmms(t.get("effects"), t.get("effectsOn", True), w.warnings, t["name"])
    if old is not None:
        holder.insert(list(holder).index(old), chain)
        holder.remove(old)
    else:
        holder.append(chain)


def _automation(w, root, tc, holder, t, param):
    """The edited lane for gain or pan: older patterns let go of the knob, a new
    automation track moves it."""
    tag = "vol" if param == "gain" else "pan"
    knob = holder.find(tag)
    if knob is not None and knob.get("id"):
        kid = knob.get("id")
        for tr in root.iter("track"):
            for pat in list(tr.findall("automationpattern")):
                for obj in [o for o in pat.findall("object") if o.get("id") == kid]:
                    pat.remove(obj)
                if not pat.findall("object"):
                    tr.remove(pat)
    pts = ((t.get("automation") or {}).get(param) or {}).get("points") or []
    if not pts:
        return
    if knob is None:
        knob = ET.SubElement(holder, tag, {"scale_type": "linear", "value": holder.get(tag, "100" if tag == "vol" else "0")})
        holder.attrib.pop(tag, None)
    if not knob.get("id"):
        knob.set("id", w.new_id())
    start = round(pts[0]["t"] * lmms.TICKS)
    end = round(pts[-1]["t"] * lmms.TICKS)
    tr = ET.SubElement(tc, "track", {"type": "5", "name": f"{t['name']} {tag}", "muted": "0", "solo": "0"})
    ET.SubElement(tr, "automationtrack")
    pat = ET.SubElement(tr, "automationpattern", {
        "pos": str(start), "len": str(max(lmms.BAR, end - start + lmms.BAR)), "name": f"{t['name']}>{'Volume' if tag == 'vol' else 'Panning'}",
        "prog": "0" if all(p.get("c") == "step" for p in pts[:-1]) else "1", "tens": "1", "mute": "0"})
    for p in pts:
        ET.SubElement(pat, "time", {"pos": str(round(p["t"] * lmms.TICKS) - start), "value": _f(p["v"] * 100)})
    ET.SubElement(pat, "object", {"id": knob.get("id")})


def _sample_clips(w, tr, t, bpm):
    for old in tr.findall("sampletco"):
        tr.remove(old)
    for c in _passes(t.get("clips") or [], bpm, w, t["name"]):
        if c.get("offset", 0) > 0.0005:
            src = w.trimmed(c, t["name"]) or ""
        else:
            src = w.sample_ref(c.get("orig"), c.get("path"), c.get("src"), t["name"])
        ET.SubElement(tr, "sampletco", {"pos": str(round(c["at"] * lmms.TICKS)), "len": str(max(1, round(c["length"] * bpm / 60 * lmms.TICKS))),
                                        "muted": "1" if c.get("mute") else "0", "src": src})


def _passes(clips, bpm, w, name):
    """Loop clips (js/audio/doc.js) as one plain clip per pass: LMMS's sample clips play once.
    A loop fitted to the tempo plays at its own speed in LMMS (no stretch there), so its passes
    run at the sound's length and the song gets a warning."""
    out = []
    for c in clips:
        if not c.get("loop"):
            out.append(c)
            continue
        if c.get("fit"):
            w.warnings.append(f"{name}: a loop fitted to the tempo plays at its own speed in LMMS")
        step = c["loop"] * bpm / 60          # beats per pass at the sound's own speed
        at, end = c["at"], c["at"] + c["span"]
        while at < end - 1e-6:
            length = min(c["loop"], (end - at) * 60 / bpm)
            out.append({**{k: v for k, v in c.items() if k not in ("loop", "span", "fit", "pitch")}, "at": at, "length": length})
            at += step
    return out


def _split_drums(song):
    """Each drum machine track (js/audio/doc.js) as one sample-player track per kit sound it
    uses, each playing its own hits: LMMS's sample player holds one sound."""
    if not any(t.get("drum") for t in song.get("tracks") or []):
        return song
    tracks = []
    for t in song["tracks"]:
        if not t.get("drum"):
            tracks.append(t)
            continue
        keys = (t.get("sampler") or {}).get("keys") or {}
        for row in t["drum"].get("kit") or []:
            p, src = int(row["p"]), keys.get(str(row["p"])) or keys.get(row["p"])
            notes = [n for n in t.get("notes") or [] if int(n["p"]) == p]
            if not src or not notes:
                continue
            tracks.append({**{k: v for k, v in t.items() if k not in ("drum", "sampler", "notes", "id", "name")},
                           "id": f"{t['id']}-{p}", "name": f"{t['name']} {row.get('name', p)}",
                           "sampler": {"src": src, "base": p, "oneshot": True}, "notes": notes})
    return {**song, "tracks": tracks}


def build(song, folder=None, mark=False):
    """(project XML bytes, warnings) for a song; `folder`: where the project will be saved
    (samples that need copying go beside it); `mark`: each track carries its song track id
    (attribute forgeid, for rendering tracks one at a time)."""
    song = _split_drums(song)
    w = Writer(song, folder)
    info = song.get("lmms") or {}
    base = lmms.stored_project(info.get("project"))
    root = copy.deepcopy(base) if base is not None else _blank_project(song)
    root.find("head").set("bpm", _f(song.get("bpm", 120)))
    tc = root.find("song/trackcontainer")
    song_tracks = tc.findall("track")
    bb_holder = next((t for t in song_tracks if t.get("type") == "1"), None)
    bbc = bb_holder.find("bbtrack/trackcontainer") if bb_holder is not None else None
    refs = {f"song:{i}": tr for i, tr in enumerate(song_tracks) if tr.get("type") in ("0", "2")}
    refs |= {f"bb:{j}": tr for j, tr in enumerate(bbc.findall("track") if bbc is not None else [])}
    used = set()
    bpm = song.get("bpm", 120)
    for t in song.get("tracks") or []:
        meta = t.get("lmms") or {}
        ref = meta.get("ref") if base is not None else None
        tr = refs.get(ref)
        kind = "2" if t["kind"] == "audio" else "0"
        if tr is not None and tr.get("type") != kind:
            tr = None
        if tr is not None:
            used.add(ref)
        else:   # a track made here
            holder = ET.Element("sampletrack", {"vol": "100", "pan": "0", "fxch": "0"}) if kind == "2" else _new_instrument(w, t)
            tr = _track_el(t, holder, kind)
            tc.append(tr)
            meta = {}
        tr.set("name", t["name"])
        tr.set("muted", "1" if t.get("mute") else "0")
        tr.set("solo", "1" if t.get("solo") else "0")
        holder = tr.find("sampletrack" if kind == "2" else "instrumenttrack")
        _knob(holder, "vol", t.get("gain", 1) * 100)
        _knob(holder, "pan", t.get("pan", 0) * 100)
        _replace_fx(w, holder, t)
        if kind == "2":
            _sample_clips(w, tr, t, bpm)
        else:
            if meta.get("mix") != lmms_import.mix_sig(t) and meta:
                sm = t.get("sampler") or {}
                if sm.get("src") and not sm.get("baked") and holder.find("instrument").get("name") == "audiofileprocessor":
                    _afp(w, holder.find("instrument"), t)
                    holder.set("basenote", str(int(sm.get("base", 69)) - 12))
                    _envelope(holder, sm.get("env"), sm.get("filter") or False)
                _chord_arp(holder, t)
            elif not meta:
                _chord_arp(holder, t)
            if not meta or lmms_import.notes_sig(t.get("notes") or []) != meta.get("sig"):
                if ref and ref.startswith("bb:"):
                    for pat in tr.findall("pattern"):   # the beat editor keeps an empty pattern
                        for n in pat.findall("note"):
                            pat.remove(n)
                    moved = copy.deepcopy(tr)
                    for pat in moved.findall("pattern"):
                        moved.remove(pat)
                    for el in moved.iter():   # its knobs get ids of their own (automation finds them by id)
                        if el.get("id") and el.get("scale_type") is not None:
                            el.set("id", w.new_id())
                    moved.append(_notes_pattern(t.get("notes") or [], t["name"]))
                    tc.append(moved)
                    w.warnings.append(f"{t['name']}: edited notes moved out of the beat editor onto a song track of its own")
                    holder = moved.find("instrumenttrack")
                    tr = moved
                else:
                    for pat in tr.findall("pattern"):
                        tr.remove(pat)
                    tr.append(_notes_pattern(t.get("notes") or [], t["name"]))
        if not meta or meta.get("autoSig") != lmms_import.auto_sig(t):
            for param in ("gain", "pan"):
                if meta or (t.get("automation") or {}).get(param):
                    _automation(w, root, tc, holder, t, param)
        if mark:
            tr.set("forgeid", t["id"])
    brought = set(info.get("refs") or [])
    for ref, tr in refs.items():   # deleted here (tracks never brought over stay, as LMMS had them)
        if ref in brought and ref not in used:
            (tc if ref.startswith("song:") else bbc).remove(tr)
    return lmms.write_project(root), w.warnings


# ---- saving, rendering, stems ---------------------------------------------------------------

def save(song, place, path, name, replace=False):
    """The project written into a save place (places.py), its samples beside it; the file's path."""
    from . import places
    folder = places._folder(place, path)
    target = folder / f"{_safe(name or song.get('name'))}.mmp"
    if not replace:
        target = places._free(target)
    data, warnings = build(song, folder)
    target.write_bytes(data)
    return str(target), warnings


TASKS = {}   # task id -> {status, what, message, result, started}


def _task(what, fn):
    tid = uuid.uuid4().hex[:10]
    TASKS[tid] = {"id": tid, "status": "running", "what": what, "message": "", "result": None, "started": time.time()}

    def run():
        try:
            TASKS[tid]["result"] = fn(lambda m: TASKS[tid].update(message=m))
            TASKS[tid]["status"] = "done"
        except Exception as e:   # shown to whoever started it
            TASKS[tid].update(status="failed", message=str(e))
    threading.Thread(target=run, daemon=True).start()
    for old in [k for k, v in TASKS.items() if time.time() - v["started"] > 86400]:
        TASKS.pop(old, None)
    return TASKS[tid]


def render_to_gallery(song, who):
    """LMMS renders the song as exported; the mix goes to the Gallery (collection Songs) beside
    the editor's own renders, to compare."""
    from . import renders

    def work(say):
        say("writing the project")
        data, warnings = build(song)
        say("LMMS is rendering")
        wav = lmms.render(data)
        name = renders.stem(song.get("name"), "song")
        out = renders.keep("audio-editor", f"{song.get('name')} (rendered by LMMS)", f"{name}-lmms.wav", wav,
                           ["-codec:a", "libmp3lame", "-b:a", "192k"], "mp3", {"song": song.get("id"), "renderer": "LMMS"},
                           {"song": song.get("id"), "renderer": "LMMS", "warnings": warnings}, who, "Songs",
                           extra={f"{name}-lmms.mmp": data})
        return out | {"warnings": warnings}
    return _task("render", work)


def stems(sid, who, only=None):
    """LMMS renders each track on its own; each becomes the track's stem (played in place of
    its notes when switched on). Saves the song when done."""
    from . import songs

    def work(say):
        song = songs.get(sid)
        if not song:
            raise ValueError("no such song")
        data, _ = build(song, mark=True)
        root = lmms.read_project(data)
        targets = [t for t in song["tracks"] if not only or t["id"] in only]
        done = {}
        for i, t in enumerate(targets):
            say(f"rendering {t['name']} ({i + 1} of {len(targets)})")
            solo = _only(root, t)
            if solo is None:
                continue
            wav = lmms.render(lmms.write_project(solo))
            done[t["id"]] = "upload:" + uploads.save(wav)["id"]
        fresh = songs.get(sid)
        for t in fresh["tracks"]:
            if t["id"] in done:
                t["stem"] = {"src": done[t["id"]], "basis": None, "on": True, "gain": t.get("gain", 1), "made": time.time()}
        saved = songs.save(fresh, who, fresh.get("rev"))
        return {"rev": saved["rev"], "tracks": len(done)}
    return _task("stems", work)


def _only(root, t):
    """The exported project (built with mark=True) with every track silent but `t`."""
    r = copy.deepcopy(root)
    found = False
    for tr in r.iter("track"):
        if tr.get("type") in ("0", "2"):
            me = tr.get("forgeid") == t["id"]
            found = found or me
            tr.set("muted", "0" if me else "1")
            tr.set("solo", "0")
    return r if found else None
