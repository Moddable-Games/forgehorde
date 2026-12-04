"""Song (YuE2): a style and lyrics in, a sung song out, with the score it followed.
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

YuE2 (m-a-p, code Apache 2.0, weights CC BY-NC 4.0: non-commercial) first writes a score
in ABC notation (melody and chords), then sings it. The score comes back with the song: edit
it (by hand or with a chat model) and give it back in "Score" to sing the same lyrics to the
changed tune.

YuE2 is outside code, so like ACE-Step in the Music tool it runs inside the engine sandbox
(tools/image-models/engine.sb: no network, writes only in a temporary folder), from its own
environment outside the projects folder (~/.local/share/forge/yue2/venv, built with
`pip install` from the pinned clone in .cache/envs/src/YuE, v0.1.6). Weights are the Hugging
Face snapshots of m-a-p/YuE2-3B and m-a-p/YuE2-Vae, read offline. On this Mac it runs on the
GPU with --low-vram (only the active half of the model on the GPU): 137 s of song took about
13 minutes and 8.5 GB at its peak (2026-12-04).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path.home()
YUE = Path(os.environ.get("FORGE_YUE2_DIR", HOME / ".local/share/forge/yue2"))
SANDBOX = HERE.parent / "image-models" / "engine.sb"
HUB = HOME / ".cache/huggingface/hub"
NEEDED = ["models--m-a-p--YuE2-3B", "models--m-a-p--YuE2-Vae"]
CLI = "import sys; from yue2.cli import main; sys.argv[0] = 'yue2'; sys.exit(main())"


def say(line):
    print(line, file=sys.stderr, flush=True)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    style = " ".join(str(inputs.get("style", "")).split())
    lyrics = str(inputs.get("lyrics", "")).strip()
    if not style or not lyrics:
        raise SystemExit("A song needs a style and lyrics")
    plan = inputs.get("plan", "full")
    score = str(inputs.get("score") or "").strip()
    seed = int(inputs.get("seed", 7))
    if not (YUE / "venv/bin/python").exists():
        raise SystemExit(f"YuE2 is not installed: needs {YUE}/venv (see the top of tools/yue2-song/run.py)")
    missing = [m for m in NEEDED if not list((HUB / m / "snapshots").glob("*"))]
    if missing:
        raise SystemExit("not downloaded: " + ", ".join(m.split("--", 1)[1].replace("--", "/") for m in missing))

    work = Path(tempfile.mkdtemp(prefix="yue2-"))
    try:
        (work / "lyrics.txt").write_text(lyrics + "\n")
        args = ["--device", "mps", "--low-vram", "--offline", "--style", style, "--lyrics-file", str(work / "lyrics.txt"),
                "--seed", str(seed), "--cot", plan, "--output", str(work / "out")]
        if score and plan != "off":
            (work / "score.abc").write_text(score + "\n")
            args += ["--abc-file", str(work / "score.abc")]
        say(f"YuE2: {'your score' if score and plan != 'off' else {'full': 'writing a melody and chords first', 'melody': 'writing a melody first', 'off': 'no score'}[plan]}, seed {seed}")
        env = {**os.environ, "HF_HUB_OFFLINE": "1", "HF_HOME": str(HOME / ".cache/huggingface"), "HOME": str(HOME),
               "TMPDIR": str(work), "PYTORCH_ENABLE_MPS_FALLBACK": "1"}
        started = time.time()
        proc = subprocess.Popen(["/usr/bin/time", "-l", "sandbox-exec", "-f", str(SANDBOX), "-D", f"WORK={work}",
                                 "-D", f"HOME={HOME}", str(YUE / "venv/bin/python"), "-I", "-c", CLI, "generate", *args],
                                cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
        tail, answer, last = [], None, ""
        for line in proc.stdout:
            line = line.rstrip()
            tail = (tail + [line])[-60:]
            if line.startswith("{") and '"status"' in line:
                answer = json.loads(line)
            elif line.startswith("[YuE2]"):
                shown = re.sub(r"\s*\|\s*elapsed.*$", "", line[7:]).strip()
                if shown != last:   # progress repeats each second
                    say(shown)
                    last = shown
        proc.wait()
        if proc.returncode != 0 or not answer or answer.get("status") != "complete":
            raise SystemExit(f"YuE2 stopped (exit code {proc.returncode}): " + " | ".join(tail[-6:])[-600:])
        peak = re.search(r"(\d+)\s+peak memory footprint", "\n".join(tail))
        song = work / answer.get("output", "out/song")   # YuE2 names a subfolder (its run id) in its answer
        result = json.loads((song / "result.json").read_text())
        shutil.copy(song / "audio.flac", outdir / "song.flac")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(song / "audio.flac"), "-b:a", "256k", str(outdir / "song.mp3")], check=True)
        shutil.copy(song / "score.abc", outdir / "score.abc")
    finally:
        shutil.rmtree(work, ignore_errors=True)

    seconds = round(result.get("audio_seconds") or 0, 1)
    took = round(time.time() - started)
    cut = [k for k, v in (answer.get("truncated") or {}).items() if v]
    text = f"{seconds:.0f} s of song in {took // 60} min {took % 60} s"
    if cut:
        text += f"; cut short ({', '.join(cut)} ran out of room: shorten the lyrics)"
    print(json.dumps({"files": ["song.mp3", "song.flac", "score.abc"], "text": text, "data": {
        "seconds": seconds, "took_seconds": took, "peak_gb": round(int(peak.group(1)) / 1e9, 1) if peak else None,
        "plan": plan, "own_score": bool(score and plan != "off"), "seed": seed, "truncated": cut,
        "timing": result.get("timing")}}))


if __name__ == "__main__":
    main()
