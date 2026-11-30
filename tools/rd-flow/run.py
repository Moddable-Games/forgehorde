"""RD Flow 64: 64 x 64 pixel art from a description, drawn on the grid with its own palette.

Retro Diffusion's inference code (MIT) is a clone in .cache/envs/src/rd-flow-64 (commit 5ba5abd, read
2026-11-28: weights from safetensors only, no remote code; its one network call is the optional caption
writer, which here goes to the local Ollama). Weights from the Hugging Face cache, offline.
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).
"""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")   # weights from the local cache only

HERE = Path(__file__).resolve().parent
CODE = Path(os.environ.get("FORGE_RDFLOW_DIR", HERE.parents[1] / ".cache/envs/src/rd-flow-64"))
sys.path.insert(0, str(CODE))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from rdflow import Pipeline, parse_hex  # noqa: E402
from rdflow.prompting import finalize, messages  # noqa: E402

OLLAMA = os.environ.get("FORGE_OLLAMA", "http://127.0.0.1:11434")
WRITER = "qwen3.5:4b"
PREVIEW = 8   # the contact sheet's nearest-neighbour scale


def say(line):
    print(line, file=sys.stderr, flush=True)


def write_caption(idea, transparent, palette, seed):
    """Retro Diffusion's caption instructions, answered by the local model (unloaded afterwards)."""
    for attempt in range(3):
        body = {"model": WRITER, "messages": messages(idea, transparent, palette, seed + attempt), "stream": False,
                "think": False, "keep_alive": 0, "options": {"temperature": 0.5 + 0.1 * attempt, "num_predict": 700}}
        req = urllib.request.Request(f"{OLLAMA}/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        answer = json.loads(urllib.request.urlopen(req, timeout=300).read())["message"]["content"]
        text = finalize(answer, transparent)
        if text:
            return text
        say(f"the description came back unusable (try {attempt + 1}), asking again")
    raise SystemExit("the local model never wrote a usable description; turn Write the description off and write one")


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    started = time.time()
    transparent = i.get("background", "transparent") == "transparent"
    palette = parse_hex([c for c in (i.get("palette") or "").replace(";", ",").split(",") if c.strip()]) \
        if (i.get("palette") or "").strip() else None
    seed, count = int(i.get("seed", 7)), int(i.get("count", 4))

    caption = i["prompt"].strip()
    if i.get("expand", "local") == "local":
        say(f"writing the description with {WRITER}")
        caption = write_caption(caption, transparent, [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in palette]
                                if palette is not None else None, seed)
        say(caption)
    elif len(caption.split()) < 40:
        say(f"{len(caption.split())} words: RD Flow 64 draws best from 120-200 word descriptions")
    (outdir / "caption.txt").write_text(caption + "\n")

    say("loading RD Flow 64")
    load_start = time.time()
    pipe = Pipeline.load()
    loaded = time.time()
    say(f"loaded in {loaded - load_start:.0f} s: {pipe.placement}")
    images = pipe(caption, n=count, seed=seed, transparent=transparent, palette=palette,
                  steps=int(i.get("steps", 16)), guidance=float(i.get("guidance", 4)))
    t = pipe.timings

    files = []
    for im, s in zip(images, t["seeds"]):
        name = f"rd-{s}.png"
        im.save(outdir / name)
        files.append(name)
    # every picture side by side at 8x, on a dark checker so transparency shows
    cols = min(count, 4)
    rows = (count + cols - 1) // cols
    cell = 64 * PREVIEW
    sheet = Image.new("RGBA", (cols * cell, rows * cell))
    tile = Image.new("RGBA", (16, 16), (52, 52, 60, 255))
    tile.paste((40, 40, 48, 255), (0, 0, 8, 8))
    tile.paste((40, 40, 48, 255), (8, 8, 16, 16))
    for y in range(0, sheet.height, 16):
        for x in range(0, sheet.width, 16):
            sheet.paste(tile, (x, y))
    for n, im in enumerate(images):
        sheet.alpha_composite(im.resize((cell, cell), Image.NEAREST), ((n % cols) * cell, (n // cols) * cell))
    sheet.save(outdir / "sheet.png")
    files += ["sheet.png", "caption.txt"]

    colours = [len(np.unique(a[a[..., 3] > 0][:, :3], axis=0)) for a in (np.asarray(im) for im in images)]
    print(json.dumps({"files": files, "text": caption, "data": {
        "model": "RD Flow 64", "seeds": t["seeds"], "colours": colours, "placement": str(pipe.placement),
        "caption_seconds": round(load_start - started, 1), "load_seconds": round(loaded - load_start, 1), "prompt_seconds": t["prompt_s"], "draw_seconds": t["draw_s"],
        "images": [{"file": f, "seed": s, "seconds": round(t["draw_s"] / count, 2)} for f, s in zip(files, t["seeds"])]}}))


if __name__ == "__main__":
    main()
