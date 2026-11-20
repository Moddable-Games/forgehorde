"""MOSS-Audio-4B-Thinking listens to sounds and says what it hears and what differs from
a description. Runs in its own environment (.cache/envs/moss-audio, settings runtimes
"moss-audio"), with OpenMOSS's code from .cache/envs/src/MOSS-Audio.
Reads {"items": [{"path", "description"}]} on stdin, prints {"results": [{"heard", "differences", "seconds"}]}.

Its own yes/no on a match is not asked for: in a test on 12 library sounds (2026-11-20) it
said "no" to every one, while its reasons were often right (a single siren where several
were asked for, a hum with no crackle). It also misheard some (arcade bleeps as bells), so
its words are notes beside CLAP's score, not a verdict.
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".cache" / "envs" / "src" / "MOSS-Audio"))

import numpy as np
import soundfile as sf
import torch
import transformers.modeling_utils as modeling_utils
from huggingface_hub import snapshot_download
from scipy.signal import resample_poly

# transformers reserves the whole model as one GPU block before loading (9.7 GB), more than
# the Mac's GPU takes in one piece; the reservation only speeds loading up
modeling_utils.caching_allocator_warmup = lambda *a, **k: None

from src.modeling_moss_audio import MossAudioModel           # noqa: E402
from src.processing_moss_audio import MossAudioProcessor     # noqa: E402

MODEL = "OpenMOSS-Team/MOSS-Audio-4B-Thinking"
LONGEST = 30   # seconds listened to


def say(line):
    print(line, file=sys.stderr, flush=True)


def load(path, rate):
    x, r = sf.read(path, dtype="float32", always_2d=True)
    x = x.mean(axis=1)[: r * LONGEST]
    if r != rate:
        g = np.gcd(r, rate)
        x = resample_poly(x, rate // g, r // g).astype(np.float32)
    return x


def main():
    job = json.loads(sys.stdin.read())
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    t0 = time.time()
    path = snapshot_download(MODEL, local_files_only=True)
    # stored in float32 (19 GB); bfloat16 halves it to fit in 16 GB
    model = MossAudioModel.from_pretrained(path, trust_remote_code=True, dtype=torch.bfloat16, device_map=device).eval()
    proc = MossAudioProcessor.from_pretrained(path, trust_remote_code=True, enable_time_marker=True)
    say(f"MOSS-Audio loaded on {device} in {time.time() - t0:.0f} s")

    def ask(audio, question):
        inputs = proc(text=question, audios=[audio], return_tensors="pt").to(model.device)
        inputs["audio_data"] = inputs["audio_data"].to(model.dtype)
        inputs["audio_input_mask"] = inputs["input_ids"] == proc.audio_token_id
        with torch.no_grad():
            ids = model.generate(**inputs, max_new_tokens=700, do_sample=False, num_beams=1, use_cache=True)
        text = proc.decode(ids[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        return text.split("</think>")[-1].strip()   # the answer after its reasoning

    results = []
    for n, item in enumerate(job["items"], 1):
        t = time.time()
        audio = load(item["path"], proc.config.mel_sr)
        heard = ask(audio, "Describe the sounds in this audio in one or two sentences.")
        differences = ask(audio, f'Compare this audio with this description: "{item["description"]}". '
                                 "In one or two sentences, say what the description asks for that the audio does not have, "
                                 "and what the audio has that the description does not mention.")
        results.append({"heard": heard, "differences": differences, "seconds": round(time.time() - t, 1)})
        say(f"MOSS-Audio listened to {n} of {len(job['items'])} in {time.time() - t:.0f} s")
    print(json.dumps({"results": results}))


if __name__ == "__main__":
    main()
