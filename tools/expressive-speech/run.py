"""Expressive speech: speaking models that clone a voice and/or act an emotion, on Apple's MLX
(mlx-audio, MIT). Runtime "mlx-audio" (.cache/envs/mlx-audio). Picked by `model`:

  qwen3-clone    Qwen3-TTS 1.7B Base (Apache 2.0): clones the reference voice from a few seconds;
                 emotion comes from the words only.
  qwen3-acted    Qwen3-TTS 1.7B CustomVoice (Apache 2.0): one of its own nine voices, acted to an
                 instruction ("angry", "whispering, nervous").
  dia            Dia 1.6B (Apache 2.0): clones the reference voice; non-verbal cues written in the
                 text: (laughs) (sighs) (gasps) (clears throat) (chuckle) ...
  voxcpm2        VoxCPM2 2B (Apache 2.0): clones the reference voice AND acts an instruction in the
                 same voice ("angry, shouting"); with the reference's words it clones closest.
  chatterbox     Chatterbox multilingual v3 (MIT): clones the reference voice; `exaggeration` turns
                 the acting up (0.3 calm, 0.8+ dramatic).
"""
import json
import re
import sys
import time
import wave
from pathlib import Path

import numpy as np

MODELS = {
    "qwen3-clone": "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16",
    "qwen3-acted": "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-bf16",
    "dia": "mlx-community/Dia-1.6B-fp16",
    "chatterbox": "mlx-community/chatterbox-multilingual-v3",
    "voxcpm2": "mlx-community/VoxCPM2-8bit",
    "higgs3": "bosonai/higgs-tts-3-4b",
}

# Higgs TTS 3 acts from control tags in the text. Plain instructions are turned into tags by keyword;
# an instruction already holding <|...|> tags is used as written.
HIGGS_WORDS = [
    (("furious", "angry", "anger"), "<|emotion:anger|>"), (("shout",), "<|style:shouting|>"),
    (("whisper",), "<|style:whispering|>"), (("sad", "tears", "grief"), "<|emotion:sadness|>"),
    (("laugh", "teasing", "amused"), "<|emotion:amusement|>"), (("overjoyed", "excited", "thrilled"), "<|emotion:enthusiasm|>"),
    (("calm", "matter-of-fact", "relaxed"), "<|emotion:contentment|>"), (("afraid", "scared", "terrified"), "<|emotion:fear|>"),
    (("proud", "confident"), "<|emotion:pride|>"), (("thoughtful", "reflective"), "<|emotion:contemplation|>"),
    (("surprised",), "<|emotion:surprise|>"), (("disgust",), "<|emotion:disgust|>"), (("slow",), "<|prosody:speed_slow|>"),
    (("fast", "quick"), "<|prosody:speed_fast|>"), (("expressive", "dramatic"), "<|prosody:expressive_high|>"),
]


def higgs_text(text, instruct):
    """Delivery tags first, then the line; a leading "Haha" gets its laughter tag."""
    instruct = (instruct or "").strip()
    if "<|" in instruct:
        tags = instruct
    else:
        low = instruct.lower()
        tags = "".join(tag for words, tag in HIGGS_WORDS if any(w in low for w in words))
    if "<|sfx:laughter|>" not in text and re.match(r"\s*(ha){2,}|\s*he(he)+", text, re.I) and "laugh" in instruct.lower():
        text = "<|sfx:laughter|>" + text
    return tags + text


def say(text):
    print(text, file=sys.stderr, flush=True)


def write_wav(path, audio, rate):
    a = np.clip(np.asarray(audio, dtype=np.float32).reshape(-1), -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((a * 32767).astype("<i2").tobytes())


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    which = inputs.get("model", "qwen3-clone")
    text = inputs["text"].strip()
    ref, ref_text = inputs.get("voice"), (inputs.get("voice_text") or "").strip()
    if which in ("qwen3-clone", "dia", "chatterbox", "voxcpm2", "higgs3") and not ref:
        raise SystemExit("This model speaks in a cloned voice: add a reference recording.")
    if which in ("qwen3-clone", "dia") and not ref_text:
        raise SystemExit("Add the words spoken in the reference recording (the model needs them to clone).")
    from mlx_audio.tts.utils import load_model
    say(f"Loading {MODELS[which]}...")
    model = load_model(MODELS[which])
    kw = {}
    if which == "qwen3-clone":
        kw = dict(ref_audio=ref, ref_text=ref_text, lang_code="auto")
    elif which == "qwen3-acted":
        kw = dict(voice=inputs.get("speaker") or "Vivian", instruct=inputs.get("instruct") or None, lang_code="auto")
    elif which == "dia":
        # Dia speaks script lines; the reference's words come first and are not repeated in the output
        text = text if text.startswith("[S1]") else f"[S1] {text}"
        kw = dict(ref_audio=ref, ref_text=ref_text if ref_text.startswith("[S1]") else f"[S1] {ref_text}")
    elif which == "voxcpm2":
        kw = dict(ref_audio=ref, instruct=inputs.get("instruct") or None)
        # "ultimate cloning" (the reference continued as a prompt, with its words) only without an
        # instruction: mlx-audio puts the prompt's words before "(instruction)", which then gets
        # spoken aloud ("Furious, shouting, hey!", heard by Whisper, 2026-11-30)
        if ref_text and not kw["instruct"]:
            kw.update(prompt_audio=ref, prompt_text=ref_text)
    elif which == "higgs3":
        text = higgs_text(text, inputs.get("instruct"))
        say(f"Tagged line: {text}")
        kw = dict(ref_audio=ref, temperature=1.0, max_new_tokens=2048)
        if ref_text:
            kw["ref_text"] = ref_text
    elif which == "chatterbox":
        kw = dict(ref_audio=ref, exaggeration=float(inputs.get("exaggeration", 0.5)), lang_code=inputs.get("language", "en"))
    say("Speaking...")
    t0 = time.time()
    parts, rate = [], None
    for r in model.generate(text=text, **kw):
        parts.append(np.asarray(r.audio))
        rate = r.sample_rate
    if not parts:
        raise SystemExit("The model made no sound.")
    stem = re.sub(r"[^A-Za-z0-9]+", "-", re.sub(r"<\|[^|]*\|>", "", text.replace("[S1]", "")))[:40].strip("-") or "speech"
    out = outdir / f"{which}-{stem}.wav"
    audio = np.concatenate([p.reshape(-1) for p in parts])
    write_wav(out, audio, rate)
    took = round(time.time() - t0, 1)
    say(f"{len(audio) / rate:.1f} s of speech in {took} s")
    print(json.dumps({"files": [out.name], "data": {"model": MODELS[which], "seconds": took,
                                                    "audio_seconds": round(len(audio) / rate, 2)}}))


if __name__ == "__main__":
    main()
