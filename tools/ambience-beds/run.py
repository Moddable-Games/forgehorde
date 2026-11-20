"""Ambience and sound effects: Stable Audio Open 1.0 and/or MOSS-SoundEffect v2.0 make the
sound; CLAP checks it, and MOSS-Audio adds notes when asked (tools/sound-check/checks.py).
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md). Models come from
the local Hugging Face cache only (no network)."""
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")

import gc
import json
import subprocess
import sys
import time
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import soundfile as sf
import torch
import diffusers.schedulers.scheduling_cosine_dpmsolver_multistep as cosine_sched
from diffusers import StableAudioPipeline
from diffusers.schedulers.scheduling_dpmsolver_sde import BrownianTreeNoiseSampler
from huggingface_hub import snapshot_download

MAX, FADE = 47.0, 3.0

# the listening checks (CLAP, MOSS-Audio) are shared with the Sound check tool
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sound-check"))
import checks  # noqa: E402
class CpuBrownianNoise(BrownianTreeNoiseSampler):
    """The scheduler's Brownian tree recurses forever when the last step asks for
    noise down to sigma 0, and is happier on the CPU: clamp the query into range
    (same fix as rpgjs tools/audio/generate.py)."""

    def __init__(self, x, sigma_min, sigma_max, seed=None, transform=lambda v: v):
        self.lo, self.hi, self.shape = float(sigma_min), float(sigma_max), x.shape
        super().__init__(x.detach().to("cpu"), self.lo, self.hi, seed, transform)

    def __call__(self, sigma, sigma_next):
        if float(sigma_next) < self.lo:
            return torch.zeros(self.shape)
        return super().__call__(min(max(float(sigma), self.lo), self.hi), min(max(float(sigma_next), self.lo), self.hi))


cosine_sched.BrownianTreeNoiseSampler = CpuBrownianNoise


def say(line):
    print(line, file=sys.stderr, flush=True)


# MOSS-SoundEffect runs in its own environment (torch 2.9, its own pinned packages) as a
# separate process, after Stable Audio has been let go, so the two never share memory.
MOSS_PYTHON = Path(__file__).resolve().parents[2] / ".cache" / "envs" / "moss-sfx" / "bin" / "python"
MOSS_MAX = 30.0
NAMES = {"sao": "Stable Audio Open", "moss": "MOSS-SoundEffect"}
FILES = {"sao": "bed", "moss": "bed-moss"}


def stable_audio(inputs, total, seed):
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    t0 = time.time()
    path = snapshot_download("stabilityai/stable-audio-open-1.0", allow_patterns=[
        "model_index.json", "scheduler/*", "text_encoder/*", "tokenizer/*", "transformer/*", "vae/*", "projection_model/*"])
    pipe = StableAudioPipeline.from_pretrained(path, torch_dtype=torch.float32).to(device)
    pipe.set_progress_bar_config(disable=True)
    sr = pipe.vae.sampling_rate
    steps = int(inputs.get("steps", 50))
    say(f"Stable Audio Open loaded on {device} in {time.time() - t0:.0f} s; {steps} steps, seed {seed}")
    audio = pipe(inputs["prompt"], negative_prompt=inputs.get("negative") or None, num_inference_steps=steps,
                 audio_end_in_s=total, num_waveforms_per_prompt=1,
                 generator=torch.Generator("cpu").manual_seed(seed)).audios[0]
    x = audio.T.float().cpu().numpy()
    del audio, pipe
    if device == "mps":
        torch.mps.empty_cache()
    gc.collect()
    return x, sr


def moss(inputs, total, seed, outdir):
    if not MOSS_PYTHON.exists():
        raise SystemExit("MOSS-SoundEffect is not set up: its environment .cache/envs/moss-sfx is missing")
    raw = outdir / "moss-raw.wav"
    job = {"prompt": inputs["prompt"], "negative": inputs.get("negative") or "", "seconds": total,
           "steps": int(inputs.get("steps", 50)), "seed": seed, "out": str(raw)}
    run = subprocess.run([str(MOSS_PYTHON), "-I", str(Path(__file__).with_name("moss_sfx.py"))], input=json.dumps(job),
                         text=True, stdout=subprocess.PIPE, stderr=None)
    if run.returncode != 0 or not raw.exists():
        raise SystemExit("MOSS-SoundEffect stopped before finishing (see the log)")
    x, sr = sf.read(raw, dtype="float32", always_2d=True)
    raw.unlink()
    return x, sr


def make(inputs, outdir, model, seed):
    loop = inputs.get("shape", "loop") == "loop"
    seconds = float(inputs["seconds"])
    total = seconds + (FADE if loop else 0)
    t1 = time.time()
    x, sr = moss(inputs, total, seed, outdir) if model == "moss" else stable_audio(inputs, total, seed)
    if not np.isfinite(x).all() or np.abs(x).max() < 1e-4:
        raise SystemExit(f"{NAMES[model]} returned silence or NaN; try another seed")
    if loop:   # crossfade the extra tail into the start so the end meets the beginning
        body_n, f = int(seconds * sr), int(FADE * sr)
        body, tail = x[:body_n].copy(), x[body_n:body_n + f]
        ramp = np.linspace(0, 1, len(tail))[:, None]
        body[:len(tail)] = body[:len(tail)] * ramp + tail * (1 - ramp)
        x = body
    x = x / max(1e-6, np.abs(x).max()) * 0.89   # peak about -1 dB
    name = FILES[model]
    sf.write(outdir / f"{name}.wav", x, sr)
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(outdir / f"{name}.wav"),
                    "-b:a", "192k", str(outdir / f"{name}.mp3")], check=True)
    say(f"{NAMES[model]}: made {len(x) / sr:.1f} s in {time.time() - t1:.0f} s")
    return x.mean(1), sr, round(time.time() - t1, 1)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    model = inputs.get("model", "sao")
    models = ["sao", "moss"] if model == "both" else [model]
    loop = inputs.get("shape", "loop") == "loop"
    seconds = float(inputs["seconds"])
    if seconds + (FADE if loop else 0) > MAX:
        raise SystemExit(f"a loop can be at most {MAX - FADE:.0f} s")
    if "moss" in models and seconds + (FADE if loop else 0) > MOSS_MAX:
        raise SystemExit(f"MOSS-SoundEffect makes at most {MOSS_MAX:.0f} s: a loop up to {MOSS_MAX - FADE:.0f} s, a one-shot up to {MOSS_MAX:.0f} s")
    seed = int(inputs.get("seed", -1))
    seed = seed if seed >= 0 else int(time.time()) % 2**31
    made = {m: make(inputs, outdir, m, seed) for m in models}
    data = {"seed": seed, "shape": inputs.get("shape", "loop")}
    files = []
    for m, (mono, sr, took) in made.items():
        prefix = "" if len(models) == 1 else f"{m}_"
        data[f"{prefix}seconds"] = round(len(mono) / sr, 1)
        data[f"{prefix}made_in_seconds"] = took
        data.update({prefix + k: v for k, v in checks.clap(mono, sr, inputs["prompt"]).items()})
        files += [f"{FILES[m]}.mp3", f"{FILES[m]}.wav"]
    if inputs.get("check", "clap") == "both":   # MOSS-Audio's notes on each, in one load of the model
        notes = checks.moss([{"path": str(outdir / f"{FILES[m]}.wav"), "description": inputs["prompt"]} for m in made])
        for m, n in zip(made, notes):
            prefix = "" if len(models) == 1 else f"{m}_"
            data[f"{prefix}heard"], data[f"{prefix}differences"] = n["heard"], n["differences"]   # MOSS-Audio's notes
    print(json.dumps({"files": files, "data": data}))


if __name__ == "__main__":
    main()
