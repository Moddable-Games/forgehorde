"""Stem Fission v1-Small (Meta, MIT code and weights): drums, bass, vocals and the rest.

Imported by run.py, `split()` starts this same file inside the engine sandbox (no network, writes only in a
temporary folder) with the environment in ~/.local/share/forge/ears. Half precision (bfloat16): at its default
precision the model takes 15 GB of GPU memory, at half precision 7.

Checked against our own LMMS songs, whose stems are known: docs/trials/dettato-stem-fission.md."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HOME = Path.home()
EARS = HOME / ".local/share/forge/ears"
SANDBOX = Path(__file__).resolve().parent.parent / "image-models" / "engine.sb"


def installed():
    return (EARS / "venv/bin/python").exists() and any((EARS / "weights/stem-fission").glob("*v1-Small-separator*.pt"))


def split(audio, sr, outdir):
    """Writes the stems of `audio` (samples x channels) into outdir as WAVs; returns their names."""
    import soundfile as sf
    work = Path(tempfile.mkdtemp(prefix="forge-fission-", dir="/private/tmp"))
    try:
        sf.write(str(work / "mix.wav"), audio, sr, subtype="FLOAT")
        shutil.copy(SANDBOX, work / "engine.sb")     # the sandbox cannot read the projects folder
        shutil.copy(__file__, work / "fission.py")
        env = {**os.environ, "HF_HUB_OFFLINE": "1", "TMPDIR": str(work)}
        done = subprocess.run(["sandbox-exec", "-f", str(work / "engine.sb"), "-D", f"WORK={work}", "-D", f"HOME={HOME}",
                               str(EARS / "venv/bin/python"), str(work / "fission.py"), str(work)],
                              cwd=work, env=env, capture_output=True, text=True)
        stems = sorted(work.glob("stem-*.wav"))
        if done.returncode or not stems:
            raise SystemExit("Stem Fission stopped: " + (done.stdout + done.stderr)[-600:])
        for s in stems:
            shutil.copy(s, outdir / s.name.removeprefix("stem-"))
        return [s.stem.removeprefix("stem-") for s in stems]
    finally:
        shutil.rmtree(work, ignore_errors=True)


def engine(work):
    sys.path.insert(0, str(EARS / "src/stem-fission"))
    import soundfile as sf
    import torch
    from stem_fission.pipeline import StemSeparator
    audio, sr = sf.read(str(work / "mix.wav"), dtype="float32", always_2d=True)
    on_gpu = torch.backends.mps.is_available()
    model = StemSeparator.from_pretrained("v1-Small", device="mps" if on_gpu else "cpu",
                                          dtype=torch.bfloat16 if on_gpu else torch.float32,
                                          weights_dir=str(EARS / "weights/stem-fission"))
    for name, stem in model.separate(torch.from_numpy(audio.T.copy()), sr).items():
        sf.write(str(work / f"stem-{name}.wav"), stem.float().numpy().T, sr, subtype="PCM_16")


if __name__ == "__main__":
    engine(Path(sys.argv[1]))
