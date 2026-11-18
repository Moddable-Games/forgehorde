"""LMMS projects (.mmp, .mmpz) into Audio editor songs that stay editable here and can go
back to LMMS (lmms_export.py) with what LMMS has that the editor does not.

What comes over:
  - tempo, time signature, every track's volume, pan, mute, solo and effects
    (lmms_effects.py), volume and pan automation (other automation stays in the project
    and plays in LMMS)
  - instrument tracks: their notes. The instrument becomes a sampler:
      audiofileprocessor: its own sample with start, end, loop, reverse, envelope,
        filter and pitch, played in the browser
      every other instrument (soundfonts, ZynAddSubFX, Kicker, TripleOscillator ...)
        and drum-synth (.ds) kits: LMMS plays each key the track uses once and the
        notes are cut into samples (cached by everything that shapes the sound,
        data/lmms-cache.json), so drum kits keep a hit per key
  - beat and bassline tracks: unrolled. Each instrument in them becomes a notes track
    holding its pattern repeated for every block placed on the song's timeline.
  - sample tracks: their clips
  - chords and arpeggios: kept as the track's settings, played by the editor
Each track records where it came from (lmms.ref, and a fingerprint of its notes), and the
original project is stored, so an export writes back everything not changed here.
Samples are found through the sample folders (lmms.py); missing ones are listed, kept
by name, and play on the synth until found.
"""
import array
import copy
import hashlib
import json
import uuid
import wave
import xml.etree.ElementTree as ET
from pathlib import Path

from . import lmms, lmms_effects, uploads
from .config import DATA

CACHE = DATA / "lmms-cache.json"
DECODABLE = (".wav", ".ogg", ".flac", ".mp3")
ONE_SHOT_PLUGINS = {"kicker"}
NOT_HEADLESS = {"vestige", "carlapatchbay", "carlarack"}   # VST hosts: need a desktop session
TAIL = 1.5   # seconds kept after a probed note ends (its release)


def uid():
    return uuid.uuid4().hex[:8]


def num(el, name, default):
    """A setting: attribute, or child element with value= (automated or log-scaled)."""
    if el is None:
        return default
    v = el.get(name)
    if v is None and el.find(name) is not None:
        v = el.find(name).get("value")
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def notes_sig(notes):
    """A fingerprint of a track's notes, the same however the JSON spells its numbers."""
    canon = sorted([round(float(n["t"]), 4), round(float(n["d"]), 4), int(n["p"]), round(float(n.get("v", 0.8)), 3),
                    round(float(n.get("pan", 0)), 3), bool(n.get("full"))] for n in notes)
    return hashlib.sha1(json.dumps(canon).encode()).hexdigest()[:16]


def _note(n, at_ticks):
    length = num(n, "len", 48)
    out = {"t": round(at_ticks / lmms.TICKS, 4), "d": round(max(length, 3) / lmms.TICKS if length > 0 else 0.25, 4),
           "p": int(num(n, "key", 57)) + 12, "v": round(min(2, max(0, num(n, "vol", 100) / 100)), 3)}
    if length <= 0:
        out["full"] = True   # a beat step: the sound plays to its end
    pan = num(n, "pan", 0)
    if pan:
        out["pan"] = round(max(-1, min(1, pan / 100)), 3)
    return out if 0 <= out["p"] <= 127 else None


def song_notes(tr):
    notes = []
    for pat in tr.findall("pattern"):
        if pat.get("muted") == "1":
            continue
        pos = num(pat, "pos", 0)
        for n in pat.findall("note"):
            x = _note(n, pos + num(n, "pos", 0))
            if x:
                notes.append(x)
    return notes


def auto_sig(t):
    return hashlib.sha1(json.dumps(t.get("automation") or {}, sort_keys=True).encode()).hexdigest()[:16]


def mix_sig(t):
    """What the instrument part of a track was on import (sampler settings, chord, arp)."""
    sm = {k: v for k, v in (t.get("sampler") or {}).items() if k not in ("off",)}
    return hashlib.sha1(json.dumps([sm, t.get("chord"), t.get("arp")], sort_keys=True).encode()).hexdigest()[:16]


# ---- beat and bassline ------------------------------------------------------------------

def _pattern_len(p):
    """Ticks a beat/bassline pattern lasts: its steps, or its notes rounded up to bars."""
    steps = num(p, "steps", 16) * lmms.BAR / 16
    end = max([num(n, "pos", 0) + max(num(n, "len", 0), 0) for n in p.findall("note")] or [0])
    return max(steps, -(-end // lmms.BAR) * lmms.BAR, lmms.BAR)


def unroll(bb_container, bb_tracks):
    """{instrument index: notes}: every beat/bassline instrument's patterns repeated over
    each block its beat/bassline track places on the timeline."""
    insts = bb_container.findall("track")
    lengths = {}
    for inst in insts:
        for p in inst.findall("pattern"):
            k = int(num(p, "pos", 0) // lmms.BAR)
            lengths[k] = max(lengths.get(k, lmms.BAR), _pattern_len(p))
    out = {}
    for j, inst in enumerate(insts):
        notes = []
        pats = {int(num(p, "pos", 0) // lmms.BAR): p for p in inst.findall("pattern")}
        for k, bb in enumerate(bb_tracks):
            p = pats.get(k)
            if p is None or bb.get("muted") == "1" or not p.findall("note"):
                continue
            for block in bb.findall("bbtco"):
                if block.get("muted") == "1":
                    continue
                start, length, step = num(block, "pos", 0), num(block, "len", lmms.BAR), lengths.get(k, lmms.BAR)
                r = 0
                while r < length:
                    for n in p.findall("note"):
                        at = r + num(n, "pos", 0)
                        if at < length:
                            x = _note(n, start + at)
                            if x:
                                notes.append(x)
                    r += step
        out[j] = sorted(notes, key=lambda n: (n["t"], n["p"]))
    return out


# ---- instruments ------------------------------------------------------------------------

def _envelope(it):
    el = it.find("eldata/elvol")
    if el is None or abs(num(el, "amt", 0)) < 0.001:
        return None
    return {k: round(num(el, a, d), 4) for k, a, d in
            [("pdel", "pdel", 0), ("att", "att", 0), ("hold", "hold", 0.5), ("dec", "dec", 0.5),
             ("sus", "sustain", 0.5), ("rel", "rel", 0.1), ("amt", "amt", 0)]}


def step_seconds(it):
    """How long LMMS plays a beat step (a note of negative length) on the sample player: its
    volume envelope's predelay, attack, hold and decay, used or not (stable-1.2 falls back
    to them; measured: 1.5625 s with the default envelope, at any tempo)."""
    el = it.find("eldata/elvol")
    sq = lambda v: 5 * v * v   # noqa: E731
    sus = num(el, "sustain", None) if el is not None else None
    if sus is None:
        sus = 1 - num(el, "sus", 0.5) if el is not None and el.get("sus") is not None else 0.5
    return round(sq(num(el, "pdel", 0)) + sq(num(el, "att", 0)) + sq(num(el, "hold", 0.5))
                 + 5 * (num(el, "dec", 0.5) * (1 - sus)) ** 2, 4)


def _filter(it):
    ed = it.find("eldata")
    if ed is None or num(ed, "fwet", 0) < 0.5:
        return None
    return {"type": int(num(ed, "ftype", 0)), "cut": num(ed, "fcut", 14000), "res": num(ed, "fres", 0.5)}


def _chord_arp(it):
    out = {}
    ch, ar = it.find("chordcreator"), it.find("arpeggiator")
    if ch is not None and ch.get("chord-enabled") == "1":
        out["chord"] = {"type": int(num(ch, "chord", 0)), "range": int(num(ch, "chordrange", 1))}
    if ar is not None and ar.get("arp-enabled") == "1":
        out["arp"] = {"type": int(num(ar, "arp", 0)), "range": int(num(ar, "arprange", 1)), "time": num(ar, "arptime", 200),
                      "gate": num(ar, "arpgate", 100), "dir": int(num(ar, "arpdir", 0)), "cycle": int(num(ar, "arpcycle", 0)),
                      "mode": int(num(ar, "arpmode", 0)), "sync": int(num(ar, "arptime_syncmode", 0)),
                      "num": int(num(ar, "arptime_numerator", 4)), "den": int(num(ar, "arptime_denominator", 4))}
    return out


def instrument_track(tr, notes, ref, bpm, cache, ctx):
    """A notes track from an LMMS instrument track (song level or inside a beat/bassline)."""
    it = tr.find("instrumenttrack")
    inst = it.find("instrument") if it is not None else None
    iname = inst.get("name") if inst is not None else None
    name = tr.get("name") or "Track"
    effects, fx_on = lmms_effects.chain_from_lmms(it.find("fxchain") if it is not None else None)
    track = {"id": uid(), "name": name[:60], "kind": "notes", "mute": tr.get("muted") == "1", "solo": tr.get("solo") == "1",
             "gain": round(min(2, num(it, "vol", 100) / 100), 4), "pan": round(max(-1, min(1, num(it, "pan", 0) / 100)), 4),
             "synth": {"wave": "sawtooth", "attack": 0.005, "release": 0.2, "cutoff": 6000}, "notes": notes,
             "effects": effects, "effectsOn": fx_on, **_chord_arp(it),
             "lmms": {"ref": ref, "instrument": iname, "sig": notes_sig(notes)}}
    _fx_channel(track, it, ctx)
    if ctx.get("group"):
        track["group"] = ctx["group"]
    if iname == "audiofileprocessor":
        afp = inst.find("audiofileprocessor")
        src = afp.get("src", "")
        path = lmms.find_sample(src)
        if path and path.suffix.lower() in DECODABLE:
            track["sampler"] = {
                "src": upload_file(path, cache), "orig": src, "path": str(path), "base": int(num(it, "basenote", 57)) + 12,
                "amp": round(num(afp, "amp", 100) / 100, 4), "loop": int(num(afp, "looped", 0)),
                "start": num(afp, "sframe", 0), "end": num(afp, "eframe", 1), "lstart": num(afp, "lframe", 0),
                "reverse": afp.get("reversed") == "1", "detune": num(it, "pitch", 0), "keys": {}, "oneshot": False}
            track["sampler"]["step"] = step_seconds(it)
            for k, v in (("env", _envelope(it)), ("filter", _filter(it))):
                if v:
                    track["sampler"][k] = v
        elif path:   # a drum-synth kit: LMMS plays it
            ctx["probes"].append((track, it, notes, bpm, True))
        else:
            track["sampler"] = {"src": None, "orig": src, "base": int(num(it, "basenote", 57)) + 12, "keys": {}, "oneshot": False}
            ctx["missing"].setdefault(src, []).append(track["name"])
    elif iname in NOT_HEADLESS or not iname:
        ctx["warnings"].append(f"{name}: the {iname} instrument cannot run outside LMMS's window; the synth plays it here")
    else:
        ctx["probes"].append((track, it, notes, bpm, False))
    return track


def upload_file(path, cache):
    key = f"file:{path}:{path.stat().st_mtime_ns}"
    if key not in cache:
        data = path.read_bytes()
        try:
            ok = uploads._kind(data) in uploads.SOUNDS
        except Exception:
            ok = False
        if not ok:
            raise ValueError(f"{path.name}: not a sound the editor can take")
        cache[key] = "upload:" + uploads.save(data)["id"]
    return cache[key]


def sample_track(tr, bpm, cache, ctx, ref):
    st = tr.find("sampletrack")
    effects, fx_on = lmms_effects.chain_from_lmms(st.find("fxchain") if st is not None else None)
    clips = []
    for tco in tr.findall("sampletco"):
        src = tco.get("src", "")
        at = num(tco, "pos", 0) / lmms.TICKS
        seconds = max(0.01, num(tco, "len", 0) / lmms.TICKS * 60 / bpm)
        path = lmms.find_sample(src)
        clip = {"id": uid(), "src": None, "orig": src, "at": round(at, 4), "offset": 0, "length": round(seconds, 4)}
        if tco.get("muted") == "1":
            clip["mute"] = True
        if path and path.suffix.lower() in DECODABLE:
            clip["src"] = upload_file(path, cache)
            clip["path"] = str(path)
        else:
            ctx["missing"].setdefault(src, []).append(tr.get("name") or "Sample track")
        clips.append(clip)
    out = {"id": uid(), "name": (tr.get("name") or "Sample track")[:60], "kind": "audio",
            "mute": tr.get("muted") == "1", "solo": tr.get("solo") == "1",
            "gain": round(min(2, num(st, "vol", 100) / 100), 4), "pan": round(num(st, "pan", 0) / 100, 4),
            "clips": clips, "effects": effects, "effectsOn": fx_on, "lmms": {"ref": ref, "sig": ""}}
    _fx_channel(out, st, ctx)
    return out


def _fx_channel(track, el, ctx):
    """The FX mixer channel's volume, when the track goes through one turned down or up."""
    ch = (el.get("fxch") if el is not None else None) or "0"
    vol = ctx.get("fxvol", {}).get(ch, 1.0)
    if ch != "0" and abs(vol - 1) > 1e-4:
        track["lmms"]["fxvol"] = round(vol, 4)


# ---- automation -------------------------------------------------------------------------

def automation(root, owners, ctx):
    """Volume and pan automation onto the tracks they move ({element: track}); the rest
    stays in the project and plays in LMMS."""
    targets = {}
    parent = {c: p for p in root.iter() for c in p}
    for el in root.iter():
        if el.tag != "object" and el.get("id"):
            targets[el.get("id")] = el
    other = set()
    for tr in root.find("song/trackcontainer").findall("track"):
        if tr.get("type") not in ("5", "6"):
            continue
        for pat in tr.findall("automationpattern"):
            if pat.get("mute") == "1":
                continue
            pos, length = num(pat, "pos", 0), num(pat, "len", lmms.BAR)
            curve = {0: "step", 1: "linear", 2: "smooth"}.get(int(num(pat, "prog", 0)), "linear")
            times = sorted(((num(t, "pos", 0), num(t, "value", 0)) for t in pat.findall("time")), key=lambda x: x[0])
            if not times:
                continue
            pts = [(p, v) for p, v in times if p <= length]
            if times[-1][0] > length and pts:   # the pattern ends before its last point: its value there
                nxt = next((p, v) for p, v in times if p > length)
                p0, v0 = pts[-1]
                pts.append((length, v0 if curve == "step" else v0 + (nxt[1] - v0) * (length - p0) / (nxt[0] - p0)))
            for obj in pat.findall("object"):
                el = targets.get(obj.get("id"))
                owner = parent.get(el) if el is not None else None
                track = owners.get(owner)
                if el is None or track is None or el.tag not in ("vol", "pan"):
                    other.add(pat.get("name") or "automation")
                    continue
                param, scale = ("gain", 100) if el.tag == "vol" else ("pan", 100)
                lane = track.setdefault("automation", {}).setdefault(param, {"points": []})
                points = [{"t": round((pos + p) / lmms.TICKS, 4), "v": round(v / scale, 4), "c": curve} for p, v in pts]
                if points:
                    points[-1]["c"] = "step"   # holds after the pattern
                lane["points"] = sorted(lane["points"] + points, key=lambda x: x["t"])
                track["lmms"]["autoId"] = track["lmms"].get("autoId", {}) | {param: obj.get("id")}
    if other:
        ctx["warnings"].append("automation of " + ", ".join(sorted(other)[:8]) + (" ..." if len(other) > 8 else "")
                               + " plays in LMMS only (stays in the project)")


# ---- the whole project ------------------------------------------------------------------

def convert(data: bytes, name: str, file_path=None):
    """(song, warnings, missing) from an LMMS project's bytes. missing: [{orig, tracks}]."""
    root = lmms.read_project(data)
    head = root.find("head")
    bpm = num(head, "bpm", 120) or 120
    container = root.find("song/trackcontainer")
    if container is None:
        raise ValueError("the project has no song")
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    ctx = {"warnings": [], "missing": {}, "probes": [],
           "fxvol": {ch.get("num"): num(ch, "volume", 1) for ch in root.iter("fxchannel")}}
    tracks, owners = [], {}
    song_tracks = container.findall("track")
    bb_tracks = [t for t in song_tracks if t.get("type") == "1"]
    for i, tr in enumerate(song_tracks):
        kind = tr.get("type")
        if kind == "0":
            t = instrument_track(tr, song_notes(tr), f"song:{i}", bpm, cache, ctx)
            owners[tr.find("instrumenttrack")] = t
            tracks.append(t)
        elif kind == "2":
            t = sample_track(tr, bpm, cache, ctx, f"song:{i}")
            owners[tr.find("sampletrack")] = t
            tracks.append(t)
        elif kind not in ("1", "5", "6"):
            ctx["warnings"].append(f"{tr.get('name')}: track type {kind} is not brought over")
    bb = bb_tracks[0].find("bbtrack/trackcontainer") if bb_tracks else None
    if bb is not None:
        unrolled = unroll(bb, bb_tracks)
        names = ", ".join(t.get("name") or "?" for t in bb_tracks)
        for j, inst in enumerate(bb.findall("track")):
            if inst.get("type") != "0" or not unrolled.get(j):
                continue
            t = instrument_track(inst, unrolled[j], f"bb:{j}", bpm, cache, ctx | {"group": "Beat and bassline"})
            t["name"] = (inst.get("name") or "Beat")[:60]
            owners[inst.find("instrumenttrack")] = t
            tracks.append(t)
        ctx["warnings"].append(f"beat and bassline tracks ({names}) unrolled into one notes track per instrument")
    automation(root, owners, ctx)
    if ctx["probes"]:
        probe(ctx["probes"], cache, ctx["warnings"])
    for t in tracks:
        t["lmms"]["autoSig"] = auto_sig(t)
        t["lmms"]["mix"] = mix_sig(t)
    CACHE.write_text(json.dumps(cache))
    last = max([n["t"] + n["d"] for t in tracks for n in t.get("notes") or []]
               + [c["at"] + c["length"] * bpm / 60 for t in tracks for c in t.get("clips") or []] + [4])
    if len(tracks) > 64:
        ctx["warnings"].append(f"{len(tracks) - 64} tracks past the 64th are left out")
        tracks = tracks[:64]
    song = {"name": name[:80] or "LMMS project", "bpm": round(bpm, 3), "bars": max(1, min(1024, int(-(-last // 4)))),
            "loop": None, "tracks": tracks,
            "lmms": {"project": lmms.keep_project(root), "file": str(file_path) if file_path else None,
                     "refs": [t["lmms"]["ref"] for t in tracks],
                     "timesig": [int(num(head, "timesig_numerator", 4)), int(num(head, "timesig_denominator", 4))],
                     "master": {"vol": num(head, "mastervol", 100), "pitch": num(head, "masterpitch", 0)}}}
    if song["lmms"]["timesig"] != [4, 4]:
        ctx["warnings"].append(f"time signature {song['lmms']['timesig'][0]}/{song['lmms']['timesig'][1]}: the editor's grid shows 4/4 bars")
    missing = [{"orig": k, "tracks": sorted(set(v))} for k, v in ctx["missing"].items()]
    blocked = sorted({str(Path(m["orig"]).expanduser().parent) for m in missing if _blocked(m["orig"])})
    if blocked:
        ctx["warnings"].append(f"macOS does not let ForgeHorde read {', '.join(blocked)}: allow the program that runs it "
                               "(System Settings, Privacy and Security, Files and Folders), copy the samples to a sample folder, or choose each file")
    for m in missing:
        if _blocked(m["orig"]):
            m["blocked"] = True
    return song, ctx["warnings"], missing


def _blocked(src):
    """True when a sample's absolute path is there but cannot be read (macOS privacy)."""
    p = Path(src).expanduser()
    try:
        return p.is_absolute() and p.is_file()
    except OSError:
        return False


# ---- LMMS plays the instruments the browser cannot ---------------------------------------

def _clean(it, sf2_unity):
    """The instrument track as LMMS should play a probe: full volume, centre, dry, no
    chords or arpeggios (the editor plays those). Ids stay: instruments such as
    ZynAddSubFX number their own parts with id attributes."""
    c = copy.deepcopy(it)
    for k in ("vol", "pan"):
        for child in c.findall(k):
            c.remove(child)
    c.set("vol", "100")
    c.set("pan", "0")
    fx = c.find("fxchain")
    if fx is not None:
        c.remove(fx)
    for tag, attr in (("arpeggiator", "arp-enabled"), ("chordcreator", "chord-enabled")):
        el = c.find(tag)
        if el is not None:
            el.set(attr, "0")
    sf = c.find("instrument/sf2player")
    if sf is not None and sf2_unity:
        sf.set("gain", "1")
    return c


def probe(probes, cache, warnings):
    """Samples of every key the probed tracks use, not cached yet: LMMS plays each alone
    in its own slot (60 bpm, so a beat is a second), then the render is cut apart."""
    if not lmms.binary():
        warnings.append("LMMS is not installed here; its instruments play on the synth")
        return
    jobs, xml_tracks, clock = [], [], 0.5
    for track, it, notes, bpm, kit in probes:
        iname = it.find("instrument").get("name")
        sf = it.find("instrument/sf2player")
        drums = (sf is not None and sf.get("bank") == "128") or iname in ONE_SHOT_PLUGINS or kit \
            or (notes and all(n.get("full") for n in notes))
        longest = max([n["d"] * 60 / bpm for n in notes if not n.get("full")] or [0.4])
        steps = bool(notes) and all(n.get("full") for n in notes)   # beat steps: LMMS picks the length
        hold = 3.0 if steps else 0.4 if drums else round(min(8.0, max(0.3, longest)), 1)
        env = _envelope(it)
        tail = TAIL + (min(4.0, 5 * env["rel"] ** 2) if env else 0)
        cleaned = _clean(it, sf is not None)
        sig_base = ET.tostring(cleaned, encoding="unicode")
        track["sampler"] = {"keys": {}, "oneshot": drums or steps, "amp": round(num(sf, "gain", 1), 3) if sf is not None else 1,
                            "baked": True, "hold": hold, "rel": round(min(4.0, 5 * env["rel"] ** 2), 3) if env else 0.01}
        missing = []
        for k in sorted({n["p"] for n in notes}):
            sig = hashlib.sha1(json.dumps([sig_base, k, hold, steps]).encode()).hexdigest()
            if sig in cache:
                track["sampler"]["keys"][str(k)] = cache[sig]
            else:
                missing.append((k, sig))
        if not missing:
            continue
        t_el = ET.Element("track", {"type": "0", "name": "probe", "muted": "0", "solo": "0"})
        t_el.append(cleaned)
        pat = ET.SubElement(t_el, "pattern", {"pos": "0", "muted": "0", "steps": "16", "type": "1", "name": "probe"})
        for k, sig in missing:
            ET.SubElement(pat, "note", {"pos": str(round(clock * lmms.TICKS)), "len": "-192" if steps else str(round(hold * lmms.TICKS)),
                                        "key": str(k - 12), "vol": "100", "pan": "0"})
            jobs.append((track, k, sig, clock, hold + tail))
            clock += hold + tail
        xml_tracks.append(t_el)
    if not jobs:
        return
    project = ET.Element("lmms-project", {"version": "1.0", "type": "song", "creator": "LMMS", "creatorversion": "1.2.2"})
    ET.SubElement(project, "head", {"bpm": "60", "mastervol": "100", "masterpitch": "0",
                                    "timesig_numerator": "4", "timesig_denominator": "4"})
    tc = ET.SubElement(ET.SubElement(project, "song"), "trackcontainer", {"type": "song"})
    tc.extend(xml_tracks)
    try:
        pcm = lmms.render(lmms.write_project(project))
    except Exception as e:
        warnings.append(f"LMMS could not play the instruments ({e}); those tracks play on the synth")
        for track, *_ in jobs:
            track.pop("sampler", None)
        return
    import io
    with wave.open(io.BytesIO(pcm)) as w:
        rate, frames = w.getframerate(), w.readframes(w.getnframes())
    samples = array.array("h", frames)
    for track, k, sig, start, slot in jobs:
        a, b = int(start * rate) * 2, int((start + slot) * rate) * 2
        cut = samples[a:b]
        end = len(cut)
        while end > 2 and max(abs(cut[end - 1]), abs(cut[end - 2])) < 24:   # trailing silence
            end -= 2
        cut = cut[:max(end, 2)]
        cache[sig] = "upload:" + uploads.save(_wav(cut, rate))["id"]
        track["sampler"]["keys"][str(k)] = cache[sig]


def _wav(samples, rate):
    import io
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())
    return buf.getvalue()


def file_path_of(path):
    return Path(path).expanduser().resolve()


def relink(song, extra_dirs=()):
    """Samples the song names but had not found: looked for again (sample folders, plus
    `extra_dirs`), searched by name in sub-folders too. Returns how many were found."""
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    found = 0
    for t in song.get("tracks") or []:
        holders = [c for c in t.get("clips") or [] if not c.get("src") and c.get("orig")]
        sm = t.get("sampler")
        if sm and not sm.get("src") and sm.get("orig") and not sm.get("keys"):
            holders.append(sm)
        for h in holders:
            path = lmms.find_sample(h["orig"], extra_dirs) or _search(h["orig"], extra_dirs)
            if path and path.suffix.lower() in DECODABLE:
                h["src"] = upload_file(path, cache)
                h["path"] = str(path)
                found += 1
    CACHE.write_text(json.dumps(cache))
    return found


def _search(orig, dirs):
    name = Path(orig).name.lower()
    for d in dirs:
        for p in Path(d).rglob("*"):
            if p.name.lower() == name and p.is_file():
                return p
    return None
