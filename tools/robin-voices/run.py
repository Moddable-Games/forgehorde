"""Robin voices tool: one line of speech in a voice described in words (or Robin's own
voice, its LoRA), optionally treated with the Neon Knights voice presets (as the Kokoro tool).

Runs in the audio runtime (the Neon Knights audio venv: torch 2.14, tokenizers, safetensors,
soundfile, pedalboard). Robin's package and weights are in ~/.local/share/forge/robin/repo
(FixedSeed/Robin; its code read 2026-11-28: safetensors only, nothing fetched when the folder
exists). On Apple silicon it runs on MPS in bf16: about 40 s to load, 45-85 s a line, 10 GB.

stdin:  {"inputs": {"text", "speaker", "voice", "lang", "cfg", "seed", "treatment"}, "outdir": "..."}
stdout: last line {"files": ["voice.wav", ...], "text": "...", "data": {...}}
"""
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")

REPO = Path.home() / ".local/share/forge/robin/repo"
VOICE_FX = "/Applications/MAMP/htdocs/rpgjs/tools/audio/voice-fx.py"


def log(line):
    print(line, file=sys.stderr, flush=True)


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    if not (REPO / "robin_v1.safetensors").exists():
        raise SystemExit(f"Robin is not downloaded: expected its files in {REPO}")
    sys.path.insert(0, str(REPO / "package"))
    import soundfile as sf
    import torch
    from robin import pieces
    from robin.pipeline import Robin

    device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
    own = i.get("speaker") == "robin"
    started = time.time()
    log(f"loading Robin on {device}" + (" with its own voice" if own else ""))
    tts = Robin.from_pretrained(str(REPO), device=device, dtype=torch.bfloat16,
                                lora=str(REPO / "robin_character_lora.safetensors") if own else None)
    loaded = time.time()
    voice = (i.get("voice") or "").strip() or None
    log("speaking")
    wav = pieces.read(tts, i["text"], voice, lang=i.get("lang", "en"), seed=int(i.get("seed", 1)),
                      cfg=float(i.get("cfg", 1.0)))
    plain = outdir / "voice-plain.wav"
    sf.write(plain, wav, pieces.RATE, subtype="PCM_24")
    files = ["voice-plain.wav"]
    treatment = i.get("treatment", "none")
    if treatment != "none":
        log(f"treatment: {treatment}")
        spec = importlib.util.spec_from_file_location("voice_fx", VOICE_FX)
        fx = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fx)
        fx.treat(str(plain), str(outdir / f"voice-{treatment}.mp3"), treatment)
        files.insert(0, f"voice-{treatment}.mp3")
    print(json.dumps({"files": files, "text": i["text"], "data": {
        "speaker": "Robin's own voice" if own else voice, "lang": i.get("lang", "en"), "treatment": treatment,
        "audio_seconds": round(len(wav) / pieces.RATE, 2), "load_seconds": round(loaded - started, 1),
        "speak_seconds": round(time.time() - loaded, 1), "device": device}}))


if __name__ == "__main__":
    main()
