"""A finished sound turned into an Audio editor song that can be edited note by note.

The stem split tool (Demucs) splits it; the To notes tool turns each stem into notes
(Basic Pitch for pitched stems, the drum pass for drums), and cuts a sample of each
stem's own sound: one clean note for a pitched stem, one hit per drum. The song gets
one notes track per stem that has notes, played by that sample, with the stem itself
kept as the track's stem (off: switch it on to hear the original part in place of the
notes), and the whole sound as a muted audio track on top to compare against.

Runs as a task (GET /api/lmms/tasks/{id}, the same store as LMMS's renders): the tool
runs wait their turn on the queue like any other run.
"""
import json
import time
import uuid
import wave

from . import jobs, songs, tools
from .lmms_export import TASKS, _task

COLLECTION = "Songs from sounds"
# per stem: the notes tool's settings, the fallback synth (when the sampler is switched off), gain
STEMS = {
    "drums": ({"kind": "drums"}, None, 0.9),
    "bass": ({"low_hz": 30, "high_hz": 500, "min_ms": 100}, {"wave": "sawtooth", "attack": 0.01, "release": 0.15, "cutoff": 900}, 0.8),
    "vocals": ({"low_hz": 80, "high_hz": 1100, "min_ms": 120}, {"wave": "triangle", "attack": 0.03, "release": 0.3, "cutoff": 2400}, 0.7),
    "piano": ({}, {"wave": "triangle", "attack": 0.005, "release": 0.5, "cutoff": 3200}, 0.6),
    "guitar": ({}, {"wave": "sawtooth", "attack": 0.005, "release": 0.3, "cutoff": 2600}, 0.6),
    "other": ({}, {"wave": "sawtooth", "attack": 0.02, "release": 0.4, "cutoff": 2200}, 0.55),
}
MIN_NOTES = 4      # a stem with fewer notes gets no track
QUIET_DB = -40     # nor does a stem quieter than this: what the split leaves of a voice in an instrumental is -46 to -55 dB


def _uid():
    return uuid.uuid4().hex[:8]


def _wait(job_ids, say, what):
    while True:
        states = {j: (jobs.get(j) or {}).get("status") for j in job_ids}
        if all(s in ("done", "failed", "cancelled") for s in states.values()):
            failed = [j for j, s in states.items() if s != "done"]
            if failed:
                raise RuntimeError(f"{what} did not finish: {', '.join(failed)}")
            return [jobs.get(j) for j in job_ids]
        waiting = sum(1 for s in states.values() if s == "queued")
        say(f"{what}: {waiting} waiting in the queue" if waiting else f"{what}: running")
        time.sleep(3)


def _length(job_id, name):
    with wave.open(str(jobs.output_path(job_id, name)), "rb") as w:
        return w.getnframes() / w.getframerate()


def _source_bpm(src):
    """The tempo the Music tool reported for a sound it made, if this is one."""
    if not src.startswith("job:"):
        return None
    job = jobs.get(src[4:].split("/")[0]) or {}
    bpm = ((job.get("result") or {}).get("data") or {}).get("bpm")
    return float(bpm) if bpm else None


def build(src, name, who, stems="4", bpm=None):
    """Start the task; its result is {"song", "name", "tracks", "bpm"}."""
    name = (name or "Song from a sound")[:80]
    clip_src = src if src.startswith(("job:", "upload:")) else f"upload:{src}"   # tools take a bare upload id, songs do not
    label = name[:80]

    def work(say):
        split = tools.submit("stem-split", {"audio": src, "stems": str(stems)}, who, COLLECTION, label)
        split = _wait([split["id"]], say, "splitting into stems")[0]
        parts = [f for f in split["result"]["files"] if f[:-4] in STEMS]
        runs = {}
        for f in parts:
            settings = STEMS[f[:-4]][0]
            runs[f[:-4]] = tools.submit("audio-notes", {"audio": f"job:{split['id']}/{f}", **settings}, who,
                                        COLLECTION, f"{label}: {f[:-4]}")["id"]
        done = dict(zip(runs, _wait(list(runs.values()), say, "turning stems into notes")))
        say("building the song")
        seconds = _length(split["id"], parts[0])
        drums = (done.get("drums") or {}).get("result", {}).get("data", {})
        tempo = float(bpm or _source_bpm(src) or drums.get("tempo") or 120)
        tempo = min(300, max(20, round(tempo, 2)))
        beat = tempo / 60
        tracks = [{"id": _uid(), "name": "Original", "kind": "audio", "gain": 1, "pan": 0, "mute": True, "solo": False,
                   "clips": [{"id": _uid(), "src": clip_src, "at": 0, "offset": 0, "length": round(seconds, 3)}]}]
        made = []
        for stem in STEMS:
            if stem not in done:
                continue
            run = done[stem]
            notes = json.loads(jobs.output_path(run["id"], "notes.json").read_text())
            data = run["result"]["data"]
            if len(notes) < MIN_NOTES or data.get("level_db", 0) < QUIET_DB:
                continue
            track = {"id": _uid(), "name": stem.capitalize(), "kind": "notes", "gain": STEMS[stem][2], "pan": 0,
                     "mute": False, "solo": False,
                     "notes": [{"t": round(n["start"] * beat, 4), "d": round(max(1 / 32, (n["end"] - n["start"]) * beat), 4),
                                "p": int(n["pitch"]), "v": round(float(n["velocity"]), 2)} for n in notes],
                     "stem": {"src": f"job:{split['id']}/{stem}.wav", "gain": 1, "on": False}}
            if stem == "drums":
                shots = data.get("one_shots") or {}
                track["sampler"] = {"keys": {str(data["pitches"][k]): f"job:{run['id']}/{f}" for k, f in shots.items()},
                                    "oneshot": True}
                track["synth"] = {"wave": "square", "attack": 0.001, "release": 0.05, "cutoff": 1200}
            else:
                track["synth"] = dict(STEMS[stem][1])
                if data.get("sample"):
                    track["sampler"] = {"src": f"job:{run['id']}/{data['sample']['file']}", "base": data["sample"]["pitch"]}
            tracks.append(track)
            made.append(f"{stem} ({len(notes)} notes)")
        doc = {"name": name, "bpm": tempo, "bars": max(1, int(seconds * beat / 4) + 1), "loop": None, "tracks": tracks}
        saved = songs.save(doc, who)
        say(f"saved: {', '.join(made)}")
        return {"song": saved["id"], "name": saved["name"], "tracks": made, "bpm": tempo, "stems_job": split["id"],
                "notes_jobs": runs}

    return _task("from-sound", work)


def task(tid):
    return TASKS.get(tid)
