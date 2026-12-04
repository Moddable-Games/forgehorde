"""Unlimited-SVG worker: runs in its own MLX environment (.cache/envs/unlimited-svg-mlx), called
by run.py. Loads the model once and makes every try asked for, each with its own seed and
temperature, stopping a try early when it starts repeating itself (the model's known failure:
"0 0 0 ..." or one path over and over until the token cap) and trying again with a new seed.

Reads on stdin: {"model": dir, "image": prepared 2048 x 2048 PNG, "outdir": dir,
"tries": [{"seed", "temperature"}], "max_tokens", "retries", "on_loop": "continue" | "restart"}.
A try that loops carries on from just before the repeat (cut back to the last complete tag) with
a new seed, as Unlimited SVG Studio's recovery does, unless on_loop is "restart".
Writes try-<n>.svg (and try-<n>.txt, the raw output) and prints one JSON line: every attempt.

The model folder's unlimited_svg_mlx.py (MIT, Xylolabs) provides the loading, the SAM attention
patch and the prefill; the sampling loop here replaces its generate().
"""
import importlib.util
import json
import re
import sys
import time
from pathlib import Path
from xml.etree import ElementTree

import mlx.core as mx
from PIL import Image

EOS = 1
LOOP_WINDOW = 480     # tokens compared when looking for a repeat
LOOP_PERIOD = 80      # longest repeating unit looked for


def say(text):
    print(text, file=sys.stderr, flush=True)


def loop_period(ids):
    """The length of the unit the last LOOP_WINDOW tokens repeat, or 0 when they do not."""
    if len(ids) < LOOP_WINDOW:
        return 0
    tail = ids[-LOOP_WINDOW:]
    return next((p for p in range(1, LOOP_PERIOD + 1) if tail[p:] == tail[:-p]), 0)


def before_loop(ids, period, tokenizer):
    """The tokens up to where the repeat began, cut back to the end of the last complete tag
    (a '>'), so a continuation starts at a clean point in the SVG."""
    start = len(ids) - period
    while start - period >= 0 and ids[start - period:start] == ids[start:start + period]:
        start -= period
    for k in range(start, max(0, start - 400), -1):   # the last '>' within 400 tokens
        if ">" in tokenizer.decode(ids[k - 1:k]):
            return ids[:k]
    return ids[:start]


def one_try(lib, model, processor, image, seed, temperature, max_tokens, prefix=()):
    """One generation; `prefix` (token ids of an unfinished SVG) is fed in after the picture and
    the prompt, and generation carries on from its end."""
    mx.random.seed(seed)
    logits, cache = lib.prefill(model, processor, image)
    ids = list(prefix)
    for at in range(0, len(ids), 512):   # feed the unfinished SVG in chunks
        chunk = mx.array(ids[at:at + 512])[None]
        logits = model.language_model(chunk, cache=cache).logits[:, -1]
        mx.eval(logits)
    started, why = time.time(), "token cap"
    for _ in range(max(0, max_tokens - len(ids))):   # the cap counts the unfinished SVG too
        if temperature > 0:
            token = mx.random.categorical(logits.astype(mx.float32) / temperature)
        else:
            token = mx.argmax(logits, axis=-1)
        mx.eval(token)
        t = token.item()
        if t == EOS:
            why = "finished"
            break
        ids.append(t)
        if len(ids) % 1000 == 0:
            say(f"  {len(ids)} tokens, {(len(ids) - len(prefix)) / (time.time() - started):.0f} a second")
            if loop_period(ids):
                why = "repeating itself"
                break
        logits = model.language_model(token[None], cache=cache).logits[:, -1]
    return ids, why, time.time() - started


def main():
    job = json.loads(sys.stdin.read())
    model_dir, outdir = Path(job["model"]), Path(job["outdir"])
    spec = importlib.util.spec_from_file_location("unlimited_svg_mlx", model_dir / "unlimited_svg_mlx.py")
    lib = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lib)
    say("Loading Unlimited-SVG...")
    model, processor = lib.load_model(str(model_dir))
    tokenizer = processor.tokenizer
    image = Image.open(job["image"]).convert("RGB")

    attempts = []
    for n, t in enumerate(job["tries"], 1):
        seed, temperature = int(t["seed"]), float(t["temperature"])
        prefix = []
        for retry in range(int(job.get("retries", 0)) + 1):
            s = seed + 1000 * retry
            say(f"Try {n}: seed {s}, temperature {temperature}" + (f", carrying on from {len(prefix)} tokens" if prefix else ""))
            ids, why, seconds = one_try(lib, model, processor, image, s, temperature, int(job["max_tokens"]), prefix)
            text = tokenizer.decode(ids)
            (outdir / f"try-{n}.txt").write_text(text, encoding="utf-8")
            match = re.search(r"<svg\b.*?</svg>", text, re.DOTALL)
            ok = False
            if match and why == "finished":
                try:
                    ElementTree.fromstring(match.group())
                    ok = True
                except ElementTree.ParseError as e:
                    why = f"not valid SVG ({e})"
            elif why == "finished":
                why = "no complete <svg>"
            attempts.append({"try": n, "seed": s, "temperature": temperature, "tokens": len(ids), "carried_on_from": len(prefix),
                             "seconds": round(seconds, 1), "outcome": "ok" if ok else why})
            if ok:
                (outdir / f"try-{n}.svg").write_text(match.group(), encoding="utf-8")
                say(f"  done: {len(ids)} tokens in {seconds:.0f} s")
                break
            more = retry < int(job.get("retries", 0))
            period = loop_period(ids) if why == "repeating itself" else 0
            if more and period and job.get("on_loop", "continue") == "continue":
                prefix = before_loop(ids, period, tokenizer)   # keep the good part, sample on from before the repeat
                say(f"  repeating itself after {len(ids)} tokens; carrying on from token {len(prefix)} with a new seed")
            else:
                prefix = []
                say(f"  failed: {why} after {len(ids)} tokens" + ("; starting again with a new seed" if more else ""))
    print(json.dumps({"attempts": attempts, "peak_gb": round(mx.get_peak_memory() / 2**30, 1)}))


if __name__ == "__main__":
    main()
