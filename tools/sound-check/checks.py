"""Listening checks shared by Sound check and Ambience and sound effects.

clap(mono, sr, prompt): CLAP scores the sound against your words and a set of other
everyday sounds; it passes when your words are its best match. Fast (seconds).

moss(items): MOSS-Audio says what it hears and what differs from the words, as notes
(about a minute per sound, its own environment; see listen.py).
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import torch
from scipy.signal import resample_poly
from transformers import ClapModel, ClapProcessor

CLAP = "laion/larger_clap_general"
# What else the sound could be: CLAP scores the words against these too.
OTHERS = ["rain falling", "road traffic", "a crowd talking", "music playing", "wind blowing", "machinery humming",
          "birds singing", "ocean waves", "an office with typing", "a kitchen with cooking", "static noise", "silence"]
MOSS_PYTHON = Path(__file__).resolve().parents[2] / ".cache" / "envs" / "moss-audio" / "bin" / "python"
_clap = None


def say(line):
    print(line, file=sys.stderr, flush=True)


def clap(mono, sr, prompt):
    global _clap
    if _clap is None:
        say("CLAP listening back")
        _clap = ClapModel.from_pretrained(CLAP).eval(), ClapProcessor.from_pretrained(CLAP)
    model, proc = _clap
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


def moss(items):
    """items: [{"path", "description"}] -> [{"heard", "differences", "seconds"}] (same order)."""
    if not MOSS_PYTHON.exists():
        raise SystemExit("MOSS-Audio is not set up: its environment .cache/envs/moss-audio is missing")
    run = subprocess.run([str(MOSS_PYTHON), "-I", str(Path(__file__).with_name("listen.py"))],
                         input=json.dumps({"items": items}), text=True, stdout=subprocess.PIPE, stderr=None)
    if run.returncode != 0:
        raise SystemExit("MOSS-Audio stopped before finishing (see the log)")
    return json.loads(run.stdout.strip().splitlines()[-1])["results"]
