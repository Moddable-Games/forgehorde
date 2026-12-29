"""Dettato (Apache 2.0, code and weights): notes from a whole mix or one instrument, grouped into
named instrument tracks. Outside code, so it runs inside the engine sandbox (no network, writes only
in a temporary folder) from its own environment, ~/.local/share/forge/ears.

Checked against our own LMMS songs, whose notes are known: docs/trials/dettato-stem-fission.md."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

HOME = Path.home()
EARS = HOME / ".local/share/forge/ears"
SANDBOX = Path(__file__).resolve().parent.parent / "image-models" / "engine.sb"


def installed():
    return (EARS / "venv/bin/python").exists() and (EARS / "src/dettato/src/dettato").is_dir()


def transcribe(path):
    """[{"name", "program", "is_drum", "notes": [{"start", "end", "pitch", "velocity"}]}] of one sound."""
    import pretty_midi
    work = Path(tempfile.mkdtemp(prefix="forge-dettato-", dir="/private/tmp"))
    try:
        sound = work / ("sound" + Path(path).suffix)
        shutil.copy(path, sound)          # the sandbox cannot read the projects folder
        shutil.copy(SANDBOX, work / "engine.sb")
        env = {**os.environ, "HF_HUB_OFFLINE": "1", "HF_HOME": str(HOME / ".cache/huggingface"),
               "PYTHONPATH": str(EARS / "src/dettato/src"), "TMPDIR": str(work)}
        done = subprocess.run(["sandbox-exec", "-f", str(work / "engine.sb"), "-D", f"WORK={work}", "-D", f"HOME={HOME}",
                               str(EARS / "venv/bin/python"), "-m", "dettato.cli", str(sound), "-o", str(work / "out")],
                              cwd=work, env=env, capture_output=True, text=True)
        midi = work / "out/sound.mid"
        if done.returncode or not midi.exists():
            raise SystemExit("Dettato stopped: " + (done.stdout + done.stderr)[-600:])
        found = pretty_midi.PrettyMIDI(str(midi))
        return [{"name": i.name, "program": int(i.program), "is_drum": i.is_drum,
                 "notes": [{"start": round(float(n.start), 3), "end": round(float(n.end), 3), "pitch": int(n.pitch),
                            "velocity": round(int(n.velocity) / 127, 2)} for n in i.notes]} for i in found.instruments]
    finally:
        shutil.rmtree(work, ignore_errors=True)
