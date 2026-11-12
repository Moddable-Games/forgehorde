"""Ambience beds: Stable Audio Open 1.0 makes the sound, CLAP checks it.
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
from scipy.signal import resample_poly
from transformers import ClapModel, ClapProcessor

MAX, FADE = 47.0, 3.0
CLAP = "laion/larger_clap_general"
# What else the sound could be: CLAP scores the prompt against these, and the
# bed passes when the prompt is the best match.
OTHERS = ["rain falling", "road traffic", "a crowd talking", "music playing", "wind blowing", "machinery humming",
          "birds singing", "ocean waves", "an office with typing", "a kitchen with cooking", "static noise", "silence"]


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


def make(inputs, outdir):
    loop = inputs.get("shape", "loop") == "loop"
    seconds = float(inputs["seconds"])
    if seconds + (FADE if loop else 0) > MAX:
        raise SystemExit(f"a loop can be at most {MAX - FADE:.0f} s")
    seed = int(inputs.get("seed", -1))
    seed = seed if seed >= 0 else int(time.time()) % 2**31
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    t0 = time.time()
    path = snapshot_download("stabilityai/stable-audio-open-1.0", allow_patterns=[
        "model_index.json", "scheduler/*", "text_encoder/*", "tokenizer/*", "transformer/*", "vae/*", "projection_model/*"])
    pipe = StableAudioPipeline.from_pretrained(path, torch_dtype=torch.float32).to(device)
    pipe.set_progress_bar_config(disable=True)
    sr = pipe.vae.sampling_rate
    steps = int(inputs.get("steps", 50))
    say(f"Stable Audio Open loaded on {device} in {time.time() - t0:.0f} s; {steps} steps, seed {seed}")
    t1 = time.time()
    audio = pipe(inputs["prompt"], negative_prompt=inputs.get("negative") or None, num_inference_steps=steps,
                 audio_end_in_s=seconds + (FADE if loop else 0), num_waveforms_per_prompt=1,
                 generator=torch.Generator("cpu").manual_seed(seed)).audios[0]
    x = audio.T.float().cpu().numpy()
    del audio, pipe
    if device == "mps":
        torch.mps.empty_cache()
    gc.collect()
    if not np.isfinite(x).all() or np.abs(x).max() < 1e-4:
        raise SystemExit("the model returned silence or NaN; try another seed")
    if loop:   # crossfade the extra tail into the start so the end meets the beginning
        body_n, f = int(seconds * sr), int(FADE * sr)
        body, tail = x[:body_n].copy(), x[body_n:body_n + f]
        ramp = np.linspace(0, 1, len(tail))[:, None]
        body[:len(tail)] = body[:len(tail)] * ramp + tail * (1 - ramp)
        x = body
    x = x / max(1e-6, np.abs(x).max()) * 0.89   # peak about -1 dB
    sf.write(outdir / "bed.wav", x, sr)
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(outdir / "bed.wav"),
                    "-b:a", "192k", str(outdir / "bed.mp3")], check=True)
    say(f"made {len(x) / sr:.1f} s in {time.time() - t1:.0f} s")
    return x.mean(1), sr, seed, round(time.time() - t1, 1)


def check(mono, sr, prompt):
    say("CLAP listening back")
    model, proc = ClapModel.from_pretrained(CLAP).eval(), ClapProcessor.from_pretrained(CLAP)
    labels = [prompt] + OTHERS
    emb = lambda out: out if torch.is_tensor(out) else out.pooler_output
    with torch.no_grad():
        t = emb(model.get_text_features(**proc(text=labels, return_tensors="pt", padding=True)))
        a = emb(model.get_audio_features(**proc(audio=[resample_poly(mono, 48000, sr).astype(np.float32)],
                                                 sampling_rate=48000, return_tensors="pt")))
    t, a = t / t.norm(dim=-1, keepdim=True), a / a.norm(dim=-1, keepdim=True)
    sim = (a @ t.T)[0].numpy()
    order = list(np.argsort(-sim))
    rank = order.index(0) + 1
    closest = [labels[i] for i in order[:3] if i != 0][:2]
    verdict = "your words are its best match" if rank == 1 else f"closest match: {labels[order[0]]}"
    say(f"CLAP: prompt ranks {rank} of {len(labels)} (score {sim[0]:.2f}); {verdict}")
    return {"clap_rank": f"{rank} of {len(labels)}", "clap_score": round(float(sim[0]), 3),
            "clap_verdict": verdict, "also_close_to": ", ".join(closest)}


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    mono, sr, seed, took = make(inputs, outdir)
    data = {"seed": seed, "seconds": round(len(mono) / sr, 1), "shape": inputs.get("shape", "loop"),
            "made_in_seconds": took, **check(mono, sr, inputs["prompt"])}
    print(json.dumps({"files": ["bed.mp3", "bed.wav"], "data": data}))


if __name__ == "__main__":
    main()
