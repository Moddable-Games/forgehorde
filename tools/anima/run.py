"""Anima: anime pictures from words (lib.py loads the model). Reads {"inputs", "outdir"} on stdin
(see docs/PLUGINS.md)."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import lib  # noqa: E402

# As in the 2026-11-21 comparison: the description first, the look as a sentence after it,
# no quality tags, a short negative list.
NEGATIVE = "lowres, bad anatomy, bad hands, text, watermark"
LOOKS = {"colour": "Anime illustration, clean line art, cel shading.",
         "manga": "Black-and-white manga illustration, ink line art, screentone shading, monochrome.", "none": ""}
SHAPES = {"square": (768, 768), "tall": (640, 960), "wide": (960, 640)}


def say(line):
    print(line, file=sys.stderr, flush=True)


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    setup, look = i.get("setup", "turbo-lora"), i.get("look", "colour")
    w, h = SHAPES[i.get("shape", "square")]
    prompt = " ".join(x for x in (i["prompt"].strip().rstrip(".") + ".", LOOKS[look]) if x)
    negative = ", ".join(x for x in (NEGATIVE, "colour" if look == "manga" else "", i.get("avoid", "").strip()) if x)
    started = time.time()
    say(f"loading Anima ({setup})")
    pipe = lib.load(setup)
    say(f"loaded in {time.time() - started:.0f} s; {w} x {h}")
    files, pictures = [], []
    for n in range(int(i.get("count", 1))):
        seed = int(i.get("seed", 7)) + n
        t = time.time()
        img = lib.draw(pipe, setup, prompt, negative, seed, w, h)
        name = f"anima-{setup}-{seed}.png"
        img.save(outdir / name)
        files.append(name)
        pictures.append({"file": name, "seed": seed, "seconds": round(time.time() - t, 1)})
        say(f"seed {seed} in {pictures[-1]['seconds']} s")
    print(json.dumps({"files": files, "data": {"model": "Anima", "setup": setup, "look": look, "width": w, "height": h,
                                                "model_licence": lib.LICENCE, "images": pictures}}))


main()
