"""Captions: what is said in a sound, with times, as SRT and WebVTT subtitles and as JSON
for the Video editor (which lays them on a caption track). Whisper large-v3-turbo from the
local Hugging Face cache, run on this machine.
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")   # the model from the local cache only

MODEL = "openai/whisper-large-v3-turbo"
RATE = 16000


def say(line):
    print(line, file=sys.stderr, flush=True)


def stamp(sec, sep):
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def split_long(cues, most):
    """Cues longer than `most` characters split in two, the time shared by length (Whisper's
    segments can run to two full sentences): at a sentence end near the middle, else a clause
    mark, else the word nearest the middle."""
    out = []
    for c in cues:
        words = c["text"].split()
        if len(c["text"]) <= most or len(words) < 4:
            out.append(c)
            continue
        # a break after a sentence or clause mark near the middle, else the word nearest it
        half, run, ends = len(c["text"]) / 2, 0, []
        for i, w in enumerate(words[:-1]):
            run += len(w) + 1
            ends.append((i + 1, run, w[-1] in ".?!,;:"))
        near = lambda e: abs(e[1] - half)  # noqa: E731
        marked = [e for e in ends if e[2] and near(e) < half * 0.6]
        sentence = [e for e in marked if words[e[0] - 1][-1] in ".?!"]
        at = min(sentence or marked or ends, key=near)[0]
        a, b = " ".join(words[:at]), " ".join(words[at:])
        mid = c["start"] + (c["end"] - c["start"]) * len(a) / max(1, len(a) + len(b))
        out += split_long([{"start": c["start"], "end": mid, "text": a}, {"start": mid, "end": c["end"], "text": b}], most)
    return out


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    import librosa
    import torch
    from transformers import pipeline

    audio, _ = librosa.load(i["audio"], sr=RATE, mono=True)
    seconds = len(audio) / RATE
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    say(f"{seconds:.1f} s of sound; loading Whisper on {device}")
    started = time.time()
    asr = pipeline("automatic-speech-recognition", model=MODEL, torch_dtype=torch.float16, device=device, ignore_warning=True)
    loaded = time.time()
    kwargs = {"task": "translate" if i.get("task") == "translate" else "transcribe"}
    if i.get("language", "auto") != "auto":
        kwargs["language"] = i["language"]
    heard = asr({"raw": audio, "sampling_rate": RATE}, return_timestamps=True, chunk_length_s=30, batch_size=4,
                generate_kwargs=kwargs)
    cues = []
    for ch in heard.get("chunks") or []:
        a, b = ch["timestamp"]
        text = ch["text"].strip()
        if not text:
            continue
        a = a or 0.0
        b = b if b is not None else min(seconds, a + 4)
        cues.append({"start": round(a, 3), "end": round(max(b, a + 0.3), 3), "text": text})
    cues = split_long(cues, int(i.get("max_chars", 84)))
    words = []
    if i.get("words") == "yes":   # a second listen, word by word, for karaoke and kinetic type
        say("listening again for each word's time")
        for ch in asr({"raw": audio, "sampling_rate": RATE}, return_timestamps="word", chunk_length_s=30, batch_size=4,
                      generate_kwargs=kwargs).get("chunks") or []:
            a, b = ch["timestamp"]
            if ch["text"].strip() and a is not None:
                words.append({"start": round(a, 3), "end": round(b if b is not None else a + 0.3, 3), "text": ch["text"].strip()})
    srt = "\n".join(f"{n}\n{stamp(c['start'], ',')} --> {stamp(c['end'], ',')}\n{c['text']}\n" for n, c in enumerate(cues, 1))
    vtt = "WEBVTT\n\n" + "\n".join(f"{stamp(c['start'], '.')} --> {stamp(c['end'], '.')}\n{c['text']}\n" for c in cues)
    (outdir / "captions.srt").write_text(srt)
    (outdir / "captions.vtt").write_text(vtt)
    (outdir / "captions.json").write_text(json.dumps({"seconds": round(seconds, 3), "cues": cues, **({"words": words} if words else {})}, indent=1))
    print(json.dumps({"files": ["captions.srt", "captions.vtt", "captions.json"], "text": heard["text"].strip(), "data": {
        "model": "Whisper large-v3-turbo", "cues": len(cues), "seconds": round(seconds, 2),
        "load_seconds": round(loaded - started, 1), "listen_seconds": round(time.time() - loaded, 1)}}))


if __name__ == "__main__":
    main()
