"""Sound check: does a sound match its description? CLAP gives a score and a pass,
MOSS-Audio says what it hears and what differs, or both.
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md)."""
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")

import json
import sys
from pathlib import Path

import librosa

sys.path.insert(0, str(Path(__file__).parent))
import checks  # noqa: E402

LISTEN = 30.0   # seconds checked, as MOSS-Audio's listen.py


def main():
    job = json.loads(sys.stdin.read())
    inputs = job["inputs"]
    how = inputs.get("check", "both")
    data = {}
    if how in ("clap", "both"):
        mono, sr = librosa.load(inputs["audio"], sr=None, mono=True, duration=LISTEN)
        data.update(checks.clap(mono, sr, inputs["description"]))
    if how in ("moss", "both"):
        heard = checks.moss([{"path": inputs["audio"], "description": inputs["description"]}])[0]
        data.update({"heard": heard["heard"], "differences": heard["differences"],   # MOSS-Audio's notes
                     "listened_in_seconds": heard["seconds"]})
    print(json.dumps({"files": [], "data": data}))


if __name__ == "__main__":
    main()
