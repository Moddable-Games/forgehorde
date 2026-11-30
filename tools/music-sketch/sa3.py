"""Stable Audio 3 Medium for the Music tool, through Stability AI's own MLX build
(github.com/Stability-AI/stable-audio-3, folder optimized/mlx, pinned commit), which
runs on Apple silicon; the PyTorch release targets CUDA. Installed in
~/.local/share/forge/sa3 (its own venv, converted weights from
stabilityai/stable-audio-3-optimized in optimized/mlx/models/mlx). The script runs
inside the engine sandbox (no network, writes only in the job's temporary folder).

Modes, all through the script's own flags:
  make     text to music
  vary     --init-audio with --init-noise-level (how far from the source)
  repaint  --init-audio with --inpaint-range START,END (the rest kept exactly)
  extend   the source padded with silence to the new length, then that tail inpainted
"""
import json
import os
import re
import subprocess
import time
from pathlib import Path

HOME = Path.home()
SA3 = Path(os.environ.get("FORGE_SA3_DIR", HOME / ".local/share/forge/sa3/optimized/mlx"))
MAX_SECONDS = 380   # the model's longest output (model card)


def say(line):
    import sys
    print(line, file=sys.stderr, flush=True)


def as_wav(src, dst, seconds=None):
    """The source as the 44.1 kHz 16-bit stereo WAV the script reads, padded with silence to seconds if given."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ac", "2", "-ar", "44100", "-sample_fmt", "s16"]
    if seconds:
        cmd += ["-af", f"apad=whole_dur={seconds}"]
    subprocess.run(cmd + [str(dst)], check=True)


def length(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def run(spec, work, sandbox):
    """Generate into work/out.wav; returns (seconds taken, peak GB, the flags that set the mode)."""
    if spec["seconds"] > MAX_SECONDS:
        raise SystemExit(f"Stable Audio 3 makes at most {MAX_SECONDS} s")
    flags = []
    if spec["mode"] != "make":
        source = work / "sa3-source.wav"
        if spec["mode"] == "extend":
            had = length(spec["source"])
            if spec["seconds"] <= had + 1:
                raise SystemExit(f"Extend: the new length must be longer than the source ({had:.0f} s)")
            as_wav(spec["source"], source, spec["seconds"])
            flags += ["--inpaint-range", f"{had:.2f},{spec['seconds']:.2f}"]
        else:
            as_wav(spec["source"], source)
            if spec["mode"] == "repaint":
                flags += ["--inpaint-range", f"{spec['start']:.2f},{spec['end']:.2f}"]
            else:
                flags += ["--init-noise-level", f"{spec['strength']:.2f}"]
        flags = ["--init-audio", str(source)] + flags
    cmd = ["/usr/bin/time", "-l", "sandbox-exec", "-f", str(sandbox), "-D", f"WORK={work}", "-D", f"HOME={HOME}",
           str(SA3 / ".venv/bin/python"), "-B", str(SA3 / "scripts/sa3_mlx.py"), "--prompt", spec["caption"],
           "--dit", "medium", "--decoder", "same-l", "--seconds", f"{spec['seconds']:g}", "--seed", str(spec["seed"]),
           "--out", str(work / "out.wav")] + flags
    say("Stable Audio 3 Medium: " + " ".join(f for f in flags if not f.startswith("/")) if flags else "Stable Audio 3 Medium: text to music")
    started = time.time()
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "HOME": str(HOME), "TMPDIR": str(work), "PYTHONDONTWRITEBYTECODE": "1"}
    proc = subprocess.Popen(cmd, cwd=SA3, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    tail = []
    for line in proc.stdout:
        line = line.rstrip()
        tail = (tail + [line])[-60:]
        shown = line.split("\r")[-1].strip()
        if shown and not re.match(r"^\s*\d+\s+[a-z ]+$", shown):
            say(shown[-300:])
    proc.wait()
    if proc.returncode != 0 or not (work / "out.wav").exists():
        raise SystemExit(f"Stable Audio 3 stopped with exit code {proc.returncode}")
    peak = re.search(r"(\d+)\s+peak memory footprint", "\n".join(tail))
    return round(time.time() - started, 1), (round(int(peak.group(1)) / 1e9, 1) if peak else None), flags


if __name__ == "__main__":
    print(json.dumps({"max_seconds": MAX_SECONDS}))
