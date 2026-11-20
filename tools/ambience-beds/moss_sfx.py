"""MOSS-SoundEffect v2.0 for the ambience-beds tool, run in its own environment
(.cache/envs/moss-sfx, Python 3.12, torch 2.9; settings: runtimes "moss-sfx").
Reads {"prompt", "negative", "seconds", "steps", "seed", "out"} on stdin and writes
a mono float WAV at 48 kHz to "out". Models come from the local Hugging Face cache only.

Three changes so it runs on a 16 GB Mac's GPU, none in OpenMOSS's own files:
- the time embedding is worked out on the CPU (the Mac's GPU has no float64)
- the rotary table is kept as complex64 (no complex128 on the Mac's GPU)
- the DiT's weights are read straight into bfloat16 (5.6 GB in float32), so the
  model never holds two float32 copies while loading
"""
import json
import os
import sys

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TORCHDYNAMO_DISABLE", "1")   # their torch.compile needs CUDA

import soundfile as sf
import torch
from moss_soundeffect_v2 import MossSoundEffectPipeline
import moss_soundeffect_v2.diffsynth.models.wan_audio_dit as audio_dit
import moss_soundeffect_v2.diffsynth.models.wan_video_dit as video_dit
import moss_soundeffect_v2.diffsynth.pipelines.wan_audio as wan_audio

MODEL = "OpenMOSS-Team/MOSS-SoundEffect-v2.0"


def say(line):
    print(line, file=sys.stderr, flush=True)


def progress(steps):
    steps = list(steps)
    for i, t in enumerate(steps):
        if i % 10 == 0:
            say(f"MOSS step {i + 1} of {len(steps)}")
        yield t


def patch_for_mac():
    embed = video_dit.sinusoidal_embedding_1d

    def embed_on_cpu(dim, position):
        return embed(dim, position.detach().to("cpu")).to(device=position.device, dtype=position.dtype)

    for module in (video_dit, audio_dit, wan_audio):
        module.sinusoidal_embedding_1d = embed_on_cpu

    freqs = audio_dit.precompute_freqs_cis
    audio_dit.precompute_freqs_cis = lambda *a, **k: freqs(*a, **k).to(torch.complex64)

    load = wan_audio.load_file
    wan_audio.load_file = lambda path, *a, **k: {
        name: (t.to(torch.bfloat16) if t.is_floating_point() else t) for name, t in load(path, *a, **k).items()}

    model = wan_audio.WanAudioModel

    def model_in_bf16(*a, **k):
        old = torch.get_default_dtype()
        torch.set_default_dtype(torch.bfloat16)
        try:
            return model(*a, **k)
        finally:
            torch.set_default_dtype(old)

    wan_audio.WanAudioModel = model_in_bf16


def main():
    job = json.loads(sys.stdin.read())
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    if device == "mps":
        patch_for_mac()
    pipe = MossSoundEffectPipeline.from_pretrained(MODEL, torch_dtype=torch.bfloat16, device=device)
    say(f"MOSS-SoundEffect loaded on {device}; {job['steps']} steps, seed {job['seed']}")
    audio = pipe(prompt=job["prompt"], negative_prompt=job.get("negative") or "", seconds=float(job["seconds"]),
                 num_inference_steps=int(job["steps"]), cfg_scale=4.0, seed=int(job["seed"]),
                 progress_bar_cmd=progress)
    wav = audio.detach().cpu().float()
    wav = wav[0] if wav.ndim == 3 else wav
    sf.write(job["out"], wav.numpy().T, pipe.sample_rate, subtype="FLOAT")
    print(json.dumps({"rate": pipe.sample_rate}))


if __name__ == "__main__":
    main()
