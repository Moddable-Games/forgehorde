"""Stem split: a song in, its parts out (drums, bass, vocals, the rest; or six
parts with guitar and piano), with Demucs (MIT) on the Mac's GPU (MPS).
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

The stems are the editable form of a mix (roadmap 7): each is a WAV the same
length as the song, so they line up in LMMS, a DAW, or lmms-song.py plans.
Weights come from the local Hugging Face cache (adefossez/HTDemucs, fetched
once outside the job; HF_HUB_OFFLINE in the job).
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")

import torch
import soundfile as sf
from demucs.apply import apply_model
from demucs.audio import convert_audio
from demucs.pretrained import get_model
import librosa

MODELS = {"4": ("htdemucs", "HTDemucs (4 stems)"), "6": ("htdemucs_6s", "HTDemucs 6s (6 stems)")}


def say(line):
    print(line, file=sys.stderr, flush=True)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    name, label = MODELS[inputs.get("stems", "4")]
    started = time.time()
    model = get_model(name)
    model.eval()
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    wav, sr = librosa.load(inputs["audio"], sr=None, mono=False)   # any of WAV, MP3, FLAC, Ogg
    wav = torch.tensor(wav if wav.ndim == 2 else wav[None], dtype=torch.float32)
    seconds = float(inputs.get("seconds") or 0)
    if seconds:
        wav = wav[:, : int(seconds * sr)]
    wav = convert_audio(wav, sr, model.samplerate, model.audio_channels)
    say(f"{label} on {device}: {wav.shape[-1] / model.samplerate:.1f} s of audio")
    ref = wav.mean(0)
    mix = (wav - ref.mean()) / (ref.std() + 1e-8)
    with torch.no_grad():
        out = apply_model(model, mix[None], device=device, shifts=int(inputs.get("shifts", 1)),
                          split=True, overlap=0.25, progress=False)[0]
    out = out * (ref.std() + 1e-8) + ref.mean()
    files = []
    for stem, audio in zip(model.sources, out):
        fname = f"{stem}.wav"
        sf.write(outdir / fname, audio.cpu().numpy().T, model.samplerate, subtype="PCM_16")
        files.append(fname)
    took = round(time.time() - started, 1)
    say(f"done in {took} s: {', '.join(model.sources)}")
    print(json.dumps({"files": files, "data": {"model": label, "model_licence": "MIT (Demucs)", "device": device,
                                               "seconds_of_audio": round(wav.shape[-1] / model.samplerate, 1),
                                               "stems": list(model.sources), "seconds": took}}))


main()
