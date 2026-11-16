"""Audio to notes: a sound in, a MIDI file and its notes out, with Spotify's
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

from basic_pitch import FilenameSuffix, build_icassp_2022_model_path
from basic_pitch.inference import predict

NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def say(line):
    print(line, file=sys.stderr, flush=True)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    started = time.time()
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
    say(f"{len(notes)} notes in {took} s")
    print(json.dumps({"files": ["notes.mid", "notes.json"], "data": {
        "model": "Basic Pitch", "model_licence": "Apache 2.0", "notes": len(notes), "seconds": took,
        "lowest": min(notes, key=lambda n: n["pitch"])["name"] if notes else None,
        "highest": max(notes, key=lambda n: n["pitch"])["name"] if notes else None,
        "pitch_classes": dict(sorted(counts.items(), key=lambda kv: -kv[1]))}}))


main()
