"""Audio to notes: a sound in, a MIDI file and its notes out, with Dettato
(dettato.py: one instrument or a whole mix, a track per instrument) or Spotify's
Basic Pitch (Apache 2.0) run through its ONNX model on the CPU (its TensorFlow
pin has no build for our Python, so the package is installed without it).
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

Best on one instrument: feed it a stem from the stem split tool. First check
(2026-11-16): the bass stem of APARTMENT_01 (trip hop, rendered from our own
song plan MUS_APT_01) gave 49 notes in 1.3 s, 48 of them the chord root or
fifth the plan plays.
"""
import json
import sys
import time
from pathlib import Path

NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def say(line):
    print(line, file=sys.stderr, flush=True)


def level_db(path):
    """The sound's RMS level in dB: a stem split leaves near-silent stems (a voice in an instrumental)."""
    import numpy as np
    import soundfile as sf
    audio, _ = sf.read(path, always_2d=True)
    return round(float(20 * np.log10(np.sqrt(np.mean(audio ** 2)) + 1e-9)), 1)


def instrument_sample(path, notes, outdir):
    """One clean note of the sound itself, so the notes can be played back with its own timbre: the
    loudest note held 0.3 to 2 s with nothing else sounding, cut with a short fade. Returns
    {"file", "pitch"} or None."""
    import numpy as np
    import librosa
    import soundfile as sf
    best, score = None, 0
    for n in notes:
        held = n["end"] - n["start"]
        if not 0.3 <= held <= 2.0:
            continue
        crowd = sum(1 for m in notes if m is not n and m["start"] < n["end"] and m["end"] > n["start"])
        if crowd:
            continue
        if n["velocity"] * min(held, 1.0) > score:
            best, score = n, n["velocity"] * min(held, 1.0)
    if not best:
        return None
    audio, sr = librosa.load(path, sr=44100, mono=False, offset=max(0, best["start"] - 0.01),
                             duration=best["end"] - best["start"] + 0.15)
    n = audio.shape[-1]
    fade = np.ones(n)
    k = min(n, int(0.08 * sr))
    fade[n - k:] = np.linspace(1, 0, k)
    audio = audio * fade
    sf.write(str(outdir / "instrument.wav"), (audio / (np.abs(audio).max() or 1) * 0.9).T, sr, subtype="PCM_16")
    return {"file": "instrument.wav", "pitch": best["pitch"]}


def drum_main(inputs, outdir, started):
    import pretty_midi
    from drums import transcribe
    notes, files, tempo = transcribe(inputs["audio"], outdir, float(inputs.get("sensitivity", 0.07)))
    midi = pretty_midi.PrettyMIDI(initial_tempo=float(inputs.get("bpm") or tempo or 120))
    kit = pretty_midi.Instrument(program=0, is_drum=True, name="Drums")
    kit.notes = [pretty_midi.Note(velocity=int(n["velocity"] * 127), pitch=n["pitch"], start=n["start"], end=n["end"]) for n in notes]
    midi.instruments.append(kit)
    midi.write(str(outdir / "notes.mid"))
    (outdir / "notes.json").write_text(json.dumps(notes, indent=0))
    took = round(time.time() - started, 1)
    counts = {}
    for n in notes:
        counts[n["name"]] = counts.get(n["name"], 0) + 1
    say(f"{len(notes)} hits ({', '.join(f'{v} {k}' for k, v in counts.items())}) in {took} s, tempo about {tempo} BPM")
    print(json.dumps({"files": ["notes.mid", "notes.json", *files], "data": {
        "model": "librosa onsets (drums)", "model_licence": "ISC", "kind": "drums", "level_db": level_db(inputs["audio"]), "notes": len(notes), "seconds": took,
        "tempo": tempo, "hits": counts, "one_shots": {f[:-4]: f for f in files},
        "pitches": {name: spec[0] for name, spec in __import__("drums").DRUMS.items()}}}))


def dettato_main(inputs, outdir, started):
    """Pitched notes from Dettato. Its drum track is left out: it misses hi-hats, our drum pass finds them."""
    import dettato
    import pretty_midi
    if not dettato.installed():
        raise SystemExit("Dettato is not installed in ~/.local/share/forge/ears; choose Basic Pitch")
    low, high = float(inputs.get("low_hz") or 0), float(inputs.get("high_hz") or 0)
    hz = lambda p: 440 * 2 ** ((p - 69) / 12)
    midi, notes, tracks = pretty_midi.PrettyMIDI(initial_tempo=float(inputs.get("bpm") or 120)), [], []
    for t in dettato.transcribe(inputs["audio"]):
        kept = [n for n in t["notes"] if hz(n["pitch"]) >= low and (not high or hz(n["pitch"]) <= high)]
        if t["is_drum"] or not kept:
            continue
        part = pretty_midi.Instrument(program=t["program"], name=t["name"])
        part.notes = [pretty_midi.Note(velocity=max(1, int(n["velocity"] * 127)), pitch=n["pitch"], start=n["start"], end=n["end"]) for n in kept]
        midi.instruments.append(part)
        tracks.append({"name": t["name"], "program": t["program"], "notes": len(kept)})
        notes += [{**n, "name": f"{NAMES[n['pitch'] % 12]}{n['pitch'] // 12 - 1}", "instrument": t["name"]} for n in kept]
    notes.sort(key=lambda n: (n["start"], n["pitch"]))
    midi.write(str(outdir / "notes.mid"))
    (outdir / "notes.json").write_text(json.dumps(notes, indent=0))
    sample, took = instrument_sample(inputs["audio"], notes, outdir), round(time.time() - started, 1)
    counts = {}
    for n in notes:
        counts[NAMES[n["pitch"] % 12]] = counts.get(NAMES[n["pitch"] % 12], 0) + 1
    say(f"{len(notes)} notes in {took} s: " + (", ".join(f"{t['name']} ({t['notes']})" for t in tracks) or "none"))
    print(json.dumps({"files": ["notes.mid", "notes.json", *([sample["file"]] if sample else [])], "data": {
        "sample": sample, "level_db": level_db(inputs["audio"]), "tracks": tracks,
        "model": "Dettato", "model_licence": "Apache 2.0", "kind": "pitched", "notes": len(notes), "seconds": took,
        "lowest": min(notes, key=lambda n: n["pitch"])["name"] if notes else None,
        "highest": max(notes, key=lambda n: n["pitch"])["name"] if notes else None,
        "pitch_classes": dict(sorted(counts.items(), key=lambda kv: -kv[1]))}}))


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    started = time.time()
    if inputs.get("kind") == "drums":
        return drum_main(inputs, outdir, started)
    if inputs.get("engine", "dettato") == "dettato":
        return dettato_main(inputs, outdir, started)
    from basic_pitch import FilenameSuffix, build_icassp_2022_model_path
    from basic_pitch.inference import predict
    _, midi, events = predict(
        inputs["audio"], build_icassp_2022_model_path(FilenameSuffix.onnx),
        onset_threshold=float(inputs.get("onset", 0.5)), frame_threshold=float(inputs.get("frame", 0.3)),
        minimum_note_length=float(inputs.get("min_ms", 127.7)),
        minimum_frequency=float(inputs.get("low_hz") or 0) or None, maximum_frequency=float(inputs.get("high_hz") or 0) or None)
    if inputs.get("bpm"):
        midi.initial_tempo = float(inputs["bpm"])   # stored for DAWs; note times stay in seconds
    midi.write(str(outdir / "notes.mid"))
    notes = sorted(({"start": round(float(s), 3), "end": round(float(e), 3), "pitch": int(p),
                     "name": f"{NAMES[int(p) % 12]}{int(p) // 12 - 1}", "velocity": round(float(a), 2)}
                    for s, e, p, a, *_ in events), key=lambda n: (n["start"], n["pitch"]))
    (outdir / "notes.json").write_text(json.dumps(notes, indent=0))
    took = round(time.time() - started, 1)
    counts = {}
    for n in notes:
        counts[NAMES[n["pitch"] % 12]] = counts.get(NAMES[n["pitch"] % 12], 0) + 1
    sample = instrument_sample(inputs["audio"], notes, outdir)
    say(f"{len(notes)} notes in {took} s" + (f"; a sample of the sound at {NAMES[sample['pitch'] % 12]}" if sample else ""))
    print(json.dumps({"files": ["notes.mid", "notes.json", *([sample["file"]] if sample else [])], "data": {
        "sample": sample, "level_db": level_db(inputs["audio"]),
        "model": "Basic Pitch", "model_licence": "Apache 2.0", "kind": "pitched", "notes": len(notes), "seconds": took,
        "lowest": min(notes, key=lambda n: n["pitch"])["name"] if notes else None,
        "highest": max(notes, key=lambda n: n["pitch"])["name"] if notes else None,
        "pitch_classes": dict(sorted(counts.items(), key=lambda kv: -kv[1]))}}))

sys.path.insert(0, str(Path(__file__).resolve().parent))   # run with -I: drums.py and dettato.py sit beside this file
main()
