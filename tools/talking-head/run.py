"""Talking head: Ampixa talkinghead (Apache 2.0) renders a portrait speaking a recording.

Runs in its own environment (runtime "talkinghead": .cache/envs/talkinghead, the package installed
from .cache/envs/src/talkinghead). Weights are fetched once, at a pinned revision, into
.cache/models/talkinghead.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("AMPIXA_TH_CACHE", str(ROOT / ".cache" / "models" / "talkinghead"))


def say(text):
    print(text, file=sys.stderr, flush=True)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    from ampixa_talkinghead import Avatar
    portrait, speech = Path(inputs["portrait"]), Path(inputs["speech"])
    stem = re.sub(r"[^A-Za-z0-9]+", "-", speech.stem).strip("-")[:40] or "speech"
    out = outdir / f"talking-{stem}.mp4"
    say("Reading the face...")
    t0 = time.time()
    try:
        avatar = Avatar(portrait)
    except (ValueError, RuntimeError) as e:
        raise SystemExit(f"No usable face in the portrait ({e}). Use a front view with the mouth visible.")
    say("Speaking...")
    gestures = "auto" if inputs.get("gestures", "auto") == "auto" else None
    avatar.speak(speech, out, emotion=inputs.get("emotion") or None,
                 head_motion=float(inputs.get("head_motion", 1.0)), gestures=gestures, seed=int(inputs.get("seed", 1) or 1))
    stats = avatar.last_stats
    say(f"{stats['frames']} frames, {stats['backend']}, {stats['ms_per_frame']} ms a frame")
    print(json.dumps({"files": [out.name], "data": {"frames": stats["frames"], "backend": stats["backend"],
                                                    "ms_per_frame": stats["ms_per_frame"], "seconds": round(time.time() - t0, 1)}}))


if __name__ == "__main__":
    main()
