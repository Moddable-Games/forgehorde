"""Kokoro voices tool: one line of speech, optionally treated.

Runs in the audio runtime (the Neon Knights audio venv, which has kokoro,
soundfile and pedalboard). Treatments come from that project's voice-fx.py,
loaded by path, so both projects share one set of presets.

stdin:  {"inputs": {"text", "voice", "speed", "treatment"}, "outdir": "..."}
stdout: last line {"files": ["voice.wav"], "text": "...", "data": {...}}
"""
import importlib.util
import json
import os
import sys
import time

import numpy as np
import soundfile as sf

VOICE_FX = "/Applications/MAMP/htdocs/rpgjs/tools/audio/voice-fx.py"
RATE = 24000


def log(line):
    print(line, file=sys.stderr, flush=True)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], job["outdir"]
    voice = inputs["voice"]
    started = time.time()
    log("loading Kokoro")
    from kokoro import KPipeline
    pipe = KPipeline(lang_code=voice[0], repo_id="hexgrad/Kokoro-82M")
    log(f"speaking with {voice}")
    audio = np.concatenate([np.asarray(chunk, dtype=np.float32)
                            for _, _, chunk in pipe(inputs["text"], voice=voice, speed=float(inputs.get("speed", 1.0)))])
    plain = os.path.join(outdir, "voice-plain.wav")
    sf.write(plain, audio, RATE)
    files = ["voice-plain.wav"]
    treatment = inputs.get("treatment", "none")
    if treatment != "none":
        log(f"treatment: {treatment}")
        spec = importlib.util.spec_from_file_location("voice_fx", VOICE_FX)
        fx = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fx)
        fx.treat(plain, os.path.join(outdir, f"voice-{treatment}.mp3"), treatment)   # voice-fx writes mp3
        files.insert(0, f"voice-{treatment}.mp3")
    seconds = len(audio) / RATE
    print(json.dumps({"files": files, "text": inputs["text"],
                      "data": {"voice": voice, "treatment": treatment, "audio_seconds": round(seconds, 2),
                               "took_seconds": round(time.time() - started, 2)}}))


if __name__ == "__main__":
    main()
