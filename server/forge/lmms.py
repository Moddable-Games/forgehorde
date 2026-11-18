"""LMMS projects (.mmp, .mmpz) into Audio editor songs, so songs made in or for LMMS
open, play and stay editable in Studio.

What comes over:
  - tempo and every track's volume, pan, mute and solo
  - instrument tracks (type 0): their patterns' notes, as a notes track. The sound is a
    sampler built from the instrument itself:
      sf2player: LMMS plays each key the track uses once (same soundfont, bank, patch,
        base note, reverb) and each note is cut into its own sample, so a General MIDI
        drum kit keeps a different hit per key. Renders are cached by everything that
        shapes the sound (data/lmms-cache.json), so songs sharing patches share samples.
      audiofileprocessor: its sample, pitched from the track's base note.
      anything else (LMMS's own synths): the editor's synth, with a warning.
  - sample tracks (type 2): their clips, as audio clips.
  - beat and bassline tracks (type 1) are not brought over yet (named in the warnings).
Samples are read only from the LMMS folders and the web folders on this machine
(ALLOWED below) and copied in as uploads.
LMMS keys are MIDI - 12; LMMS counts 48 ticks to a beat.
"""
import array
import copy
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import wave
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

from . import uploads
from .config import DATA

LMMS = "/Applications/LMMS.app/Contents/MacOS/lmms"
HOME = Path.home()
SAMPLE_DIRS = [HOME / "Documents/lmms/samples", HOME / "Documents/lmms"]
ALLOWED = [HOME / "Documents/lmms", Path("/Applications/MAMP/htdocs"), Path("/Applications/LMMS.app")]
CACHE = DATA / "lmms-cache.json"
TICKS = 48                 # per beat
SLOT_DRUM, SLOT_NOTE = 1.6, 3.2   # seconds per probed key (hold plus tail)
HOLD_DRUM, HOLD_NOTE = 0.4, 2.2   # seconds the probe note is held
SOUND_EXT = (".wav", ".ogg", ".flac", ".mp3")


def read_project(data: bytes):
    """The project's XML root from .mmp bytes, or .mmpz (Qt's qCompress: 4-byte length, then zlib)."""
    text = data.lstrip()
    if not text.startswith(b"<"):
        text = zlib.decompress(data[4:])
    root = ET.fromstring(text)
    if root.tag != "lmms-project":
        raise ValueError("not an LMMS project")
    return root


def _sample_path(src):
    """A sample a project names, found on this machine and inside ALLOWED; else None."""
    p = Path(src).expanduser()
    tries = [p] if p.is_absolute() else [d / src for d in SAMPLE_DIRS]
    for t in tries:
        try:
            r = t.resolve(strict=True)
        except OSError:
            continue
        if r.suffix.lower() in SOUND_EXT and r.is_file() and any(r.is_relative_to(a.resolve()) for a in ALLOWED if a.exists()):
            return r
    return None


def _upload_file(path, cache):
    key = f"file:{path}:{path.stat().st_mtime_ns}"
    if key not in cache:
        data = path.read_bytes()
        if not uploads_ok(data):
            raise ValueError(f"{path.name}: not a sound the editor can take")
        cache[key] = "upload:" + uploads.save(data)["id"]
    return cache[key]


def uploads_ok(data):
    try:
        return uploads._kind(data) in uploads.SOUNDS
    except Exception:
        return False


def _num(el, name, default):
    try:
        return float(el.get(name, default))
    except (TypeError, ValueError):
        return default


def convert(data: bytes, name: str):
    """(song, warnings) from an LMMS project's bytes."""
    root = read_project(data)
    head = root.find("head")
    bpm = _num(head.find("bpm"), "value", 0) if head is not None and head.find("bpm") is not None else 0
    bpm = bpm or _num(head, "bpm", 120) if head is not None else 120
    warnings, tracks, probes = [], [], []
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    container = root.find("song/trackcontainer")
    if container is None:
        raise ValueError("the project has no song")
    last_beat = 0
    for tr in container.findall("track"):
        kind, tname = tr.get("type"), tr.get("name") or "Track"
        common = {"name": tname[:60], "mute": tr.get("muted") == "1", "solo": tr.get("solo") == "1"}
        if kind == "0":
            it = tr.find("instrumenttrack")
            inst = it.find("instrument") if it is not None else None
            iname = inst.get("name") if inst is not None else None
            notes = []
            for pat in tr.findall("pattern"):
                if pat.get("muted") == "1":
                    continue
                pos = _num(pat, "pos", 0)
                for n in pat.findall("note"):
                    length = _num(n, "len", 48)
                    t = (pos + _num(n, "pos", 0)) / TICKS
                    d = max(length if length > 0 else 12, 3) / TICKS
                    p = int(_num(n, "key", 57)) + 12
                    if 0 <= p <= 127:
                        notes.append({"t": round(t, 4), "d": round(d, 4), "p": p, "v": round(min(1, _num(n, "vol", 100) / 100), 2)})
                        last_beat = max(last_beat, t + d)
            track = {**common, "kind": "notes", "gain": round(min(2, _num(it, "vol", 100) / 100), 3),
                     "pan": round(max(-1, min(1, _num(it, "pan", 0) / 100)), 3),
                     "synth": {"wave": "sawtooth", "attack": 0.005, "release": 0.2, "cutoff": 6000}, "notes": notes}
            if iname == "sf2player":
                sf = inst.find("sf2player")
                drums = sf.get("bank") == "128"
                track["sampler"] = {"keys": {}, "oneshot": drums, "amp": round(_num(sf, "gain", 1), 3)}
                probes.append((track, it, sorted({n["p"] for n in notes}), drums))
            elif iname == "audiofileprocessor":
                afp = inst.find("audiofileprocessor")
                path = _sample_path(afp.get("src", ""))
                if path:
                    track["sampler"] = {"src": _upload_file(path, cache), "base": int(_num(it, "basenote", 57)) + 12,
                                        "amp": round(_num(afp, "amp", 100) / 100, 3), "loop": afp.get("looped", "0") != "0",
                                        "oneshot": False}
                else:
                    warnings.append(f"{tname}: sample {afp.get('src')!r} not found here; the synth plays it")
            else:
                warnings.append(f"{tname}: LMMS instrument {iname!r} has no sampler here; the synth plays it")
            tracks.append(track)
        elif kind == "2":
            clips = []
            for tco in tr.findall("sampletco"):
                path = _sample_path(tco.get("src", ""))
                if not path:
                    warnings.append(f"{tname}: sample {tco.get('src')!r} not found here")
                    continue
                at = _num(tco, "pos", 0) / TICKS
                seconds = _num(tco, "len", 0) / TICKS * 60 / bpm
                clips.append({"src": _upload_file(path, cache), "at": round(at, 4), "offset": 0, "length": round(max(0.01, seconds), 4)})
                last_beat = max(last_beat, at + seconds * bpm / 60)
            st = tr.find("sampletrack")
            tracks.append({**common, "kind": "audio", "gain": round(min(2, _num(st, "vol", 100) / 100), 3) if st is not None else 1,
                           "pan": round(_num(st, "pan", 0) / 100, 3) if st is not None else 0, "clips": clips})
        else:
            warnings.append(f"{tname}: beat and bassline tracks are not brought over yet")
    if probes:
        _probe(probes, bpm, cache, warnings)
    CACHE.write_text(json.dumps(cache))
    song = {"name": name[:80] or "LMMS project", "bpm": round(bpm, 3), "bars": max(1, min(1024, int(-(-last_beat // 4)))),
            "loop": None, "tracks": tracks}
    return song, warnings


def _signature(it, key):
    """Everything about an sf2 instrument track that shapes one key's sound."""
    sf = it.find("instrument/sf2player")
    attrs = {k: v for k, v in sorted(sf.attrib.items()) if k != "gain"}   # gain is applied by the editor
    return hashlib.sha1(json.dumps([attrs, it.get("basenote", "57"), it.get("pitch", "0"), key]).encode()).hexdigest()


def _probe(probes, bpm, cache, warnings):
    """Samples for the sf2 tracks' keys that are not cached yet: one LMMS render of every
    missing key, each held alone in its own slot, then cut apart."""
    if not Path(LMMS).exists():
        warnings.append("LMMS is not installed here; soundfont tracks play on the synth")
        return
    jobs = []   # (track, key, signature, start seconds, slot seconds)
    xml_tracks = []
    clock = 0.5
    for track, it, keys, drums in probes:
        slot, hold = (SLOT_DRUM, HOLD_DRUM) if drums else (SLOT_NOTE, HOLD_NOTE)
        missing = []
        for k in keys:
            sig = _signature(it, k)
            if sig in cache:
                track["sampler"]["keys"][str(k)] = cache[sig]
            else:
                missing.append((k, sig))
        if not missing:
            continue
        t_el = ET.Element("track", {"type": "0", "name": "probe", "muted": "0", "solo": "0"})
        inst = copy.deepcopy(it)
        inst.set("vol", "100"); inst.set("pan", "0")
        sf = inst.find("instrument/sf2player")
        sf.set("gain", "1")
        t_el.append(inst)
        pat = ET.SubElement(t_el, "pattern", {"pos": "0", "muted": "0", "steps": "16", "type": "1", "name": "probe"})
        for k, sig in missing:   # at 60 bpm a beat is a second: 48 ticks
            ET.SubElement(pat, "note", {"pos": str(round(clock * TICKS)), "len": str(round(hold * TICKS)),
                                        "key": str(k - 12), "vol": "100", "pan": "0"})
            jobs.append((track, k, sig, clock, slot))
            clock += slot
        xml_tracks.append(t_el)
    if not jobs:
        return
    project = ET.Element("lmms-project", {"version": "1.0", "type": "song", "creator": "LMMS", "creatorversion": "1.2.2"})
    head = ET.SubElement(project, "head", {"mastervol": "100", "masterpitch": "0"})
    ET.SubElement(head, "bpm", {"value": "60"})
    ET.SubElement(head, "timesig_numerator", {"value": "4"})
    ET.SubElement(head, "timesig_denominator", {"value": "4"})
    tc = ET.SubElement(ET.SubElement(project, "song"), "trackcontainer", {"type": "song"})
    for t_el in xml_tracks:
        tc.append(t_el)
    with tempfile.TemporaryDirectory() as tmp:
        mmp, raw, pcm = Path(tmp, "probe.mmp"), Path(tmp, "probe.wav"), Path(tmp, "probe16.wav")
        mmp.write_text('<?xml version="1.0"?>\n<!DOCTYPE lmms-project>\n' + ET.tostring(project, encoding="unicode"))
        done = subprocess.run([LMMS, "render", str(mmp), "--format", "wav", "--output", str(raw)], capture_output=True, timeout=900)
        ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
        if done.returncode != 0 or not raw.exists():
            warnings.append("LMMS could not render the soundfont notes; those tracks play on the synth")
            return
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(raw), "-ac", "2", "-ar", "44100", "-sample_fmt", "s16", str(pcm)], check=True)
        with wave.open(str(pcm)) as w:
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
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(samples.tobytes())
    return buf.getvalue()
