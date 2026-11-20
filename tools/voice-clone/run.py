"""New lines in a voice like a reference recording, with MOSS-TTS-Nano (Apache 2.0).
Reads {"inputs", "outdir"} on stdin (docs/PLUGINS.md); prints {files, data}.

Runs the model's own infer.py (checkout in .cache/envs/src/MOSS-TTS-Nano, venv
.cache/envs/moss-nano = runtime "moss") once per take, offline: the weights and the audio
tokenizer's code (trust_remote_code) come from the Hugging Face cache as first downloaded.
WeTextProcessing is not installed, so its normalisation is off. The model peaks at full
scale, so each take is brought to -1 dBFS peak, then written as WAV and MP3.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

FORGE = Path(__file__).resolve().parents[2]
REPO = FORGE / ".cache" / "envs" / "src" / "MOSS-TTS-Nano"
PEAK_DB = -1.0
MAX_REF_S = 20


def say(line):
    print(line, file=sys.stderr, flush=True)


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    text = i["text"].strip()
    takes, seed = int(i.get("takes", 2)), int(i.get("seed", 42))
    work = outdir / ".work"
    work.mkdir(exist_ok=True)
    ref = work / "reference.wav"
    ffmpeg("-i", i["voice"], "-t", str(MAX_REF_S), "-ac", "1", "-ar", "48000", str(ref))
    ref_s = sf.info(ref).duration
    if ref_s < 2:
        raise SystemExit(f"The reference is only {ref_s:.1f} s long; give it at least 3 seconds of speech")
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "PYTHONUNBUFFERED": "1"}
    files, per = [], []
    for n in range(takes):
        s = seed + n
        raw = work / f"take-{n + 1}.wav"
        say(f"take {n + 1} of {takes} (seed {s})")
        t0 = time.time()
        r = subprocess.run([sys.executable, "infer.py", "--prompt-audio-path", str(ref), "--text", text,
                            "--output-audio-path", str(raw), "--seed", str(s), "--disable-wetext-processing"],
                           cwd=REPO, env=env, capture_output=True, text=True)
        if r.returncode or not raw.exists():
            say(r.stderr[-2000:])
            raise SystemExit(f"MOSS-TTS-Nano failed on take {n + 1}")
        audio, rate = sf.read(raw, always_2d=False)
        peak = float(np.max(np.abs(audio))) or 1.0
        audio = audio * (10 ** (PEAK_DB / 20) / peak)
        wav, mp3 = outdir / f"take-{n + 1}.wav", f"take-{n + 1}.mp3"
        sf.write(wav, audio, rate, subtype="PCM_16")
        ffmpeg("-i", str(wav), "-b:a", "192k", str(outdir / mp3))
        took = round(time.time() - t0, 1)
        per.append({"file": mp3, "seed": s, "seconds": took})
        files += [mp3, wav.name]
        say(f"take {n + 1}: {len(audio) / rate:.1f} s of speech in {took} s (peak was {20 * np.log10(peak):+.1f} dBFS)")
    for f in work.iterdir():
        f.unlink()
    work.rmdir()
    print(json.dumps({"files": files, "data": {"images": per, "reference_seconds": round(ref_s, 1), "takes": takes}}))


if __name__ == "__main__":
    main()
