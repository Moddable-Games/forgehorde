"""Faceset: a character's 12 dialogue expressions from one picture of them, in RPGJS Studio's
faceset format (1024 x 1024, 3 columns x 4 rows, cells 341 x 256, Studio's order: neutral,
tired, thoughtful / happy, playful, relieved / angry, annoyed, suspicious / sad, terrified,
ashamed), as rpgjs's make-faceset.mjs makes from a ChatGPT sheet.

FLUX.2 Klein draws the neutral portrait from the character picture, then each other
expression as an edit of that portrait (the character picture as second reference), so the
face, framing, light and background stay the same from cell to cell. The engine runs
sandboxed, as in the Generate tool (tools/image-models/engine.sb).
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
SANDBOX = HERE.parent / "image-models" / "engine.sb"
HOME = Path.home()
HUB = Path(os.environ.get("HF_HUB_CACHE", HOME / ".cache/huggingface/hub"))
MFLUX = Path(os.environ.get("FORGE_MFLUX_BIN", HOME / ".local/share/forge/mflux-venv/bin"))
MODELS = {"flux2-klein-4b": ("flux2-klein-4b-mflux-q4", "FLUX.2 Klein 4B", "Apache 2.0"),
          "flux2-klein-9b": ("flux2-klein-9b-mflux-q4", "FLUX.2 Klein 9B", "FLUX non-commercial licence")}
SIZE, COLS, ROWS = 1024, 3, 4
DRAW_W, DRAW_H = 1024, 768          # the cells' 4:3 shape, drawn large then scaled down
# Studio's order (the game picks expressions by position) and how each one looks.
EXPRESSIONS = [
    ("neutral", "calm and relaxed"), ("tired", "heavy eyelids, a slight slump"),
    ("thoughtful", "looking aside, a hand near the chin"), ("happy", "a warm smile"),
    ("playful", "a cheeky grin or a wink"), ("relieved", "eyes closed, a soft smile"),
    ("angry", "frowning, shouting"), ("annoyed", "narrowed eyes, a flat mouth"),
    ("suspicious", "one eyebrow raised, a side glance"), ("sad", "downcast eyes, a small frown"),
    ("terrified", "wide eyes, an open mouth"), ("ashamed", "looking down, blushing"),
]
# With the face never shown, only the eyes' glow, the head and the hands can act.
HIDDEN = {
    "neutral": "the eyes glow steadily, the head level", "tired": "the eye glow dimmed to half-closed slits, the head drooping",
    "thoughtful": "the head tilted aside, a hand raised near where the chin would be", "happy": "the eye glow curved upward like smiling eyes, the head lifted",
    "playful": "one eye glow narrowed in a wink, the head cocked", "relieved": "the eye glow dimmed to soft closed arcs, the shoulders lowered",
    "angry": "the eye glow blazing and slanted down sharply, the head thrust forward", "annoyed": "the eye glow narrowed to flat lines",
    "suspicious": "one eye glow narrowed, the head turned in a side glance", "sad": "the eye glow dim and slanted downward, the head bowed",
    "terrified": "the eye glow wide and round, the head pulled back", "ashamed": "the head bowed low, the eye glow looking down",
}
STYLES = {"anime": "a detailed anime illustration with soft neon rim light",
          "photo": "a photorealistic portrait photograph with soft neon rim light",
          "comic": "a western comic illustration with bold ink lines and flat colour, neon rim light",
          "pixel": "detailed pixel art with a limited palette and crisp pixels, neon rim light"}
BACKGROUND = "a smooth dark purple-to-black gradient background, nothing else behind them"


def say(line):
    print(line, file=sys.stderr, flush=True)


def cached(pattern):
    found = sorted(glob.glob(str(HUB / pattern)))
    if not found:
        raise SystemExit(f"not downloaded: {pattern} (add it on the Models download first)")
    return found[-1]


def flatten(src, dst):
    """References go in as RGB: transparent areas on mid grey, as in the Generate tool."""
    im = Image.open(src).convert("RGBA")
    ground = Image.new("RGBA", im.size, (128, 128, 128, 255))
    ground.alpha_composite(im)
    ground.convert("RGB").save(dst)
    return dst


def engine_run(argv, work):
    """One engine command, sandboxed: stream its log, return (exit code, peak GB)."""
    cmd = ["/usr/bin/time", "-l", "sandbox-exec", "-f", str(SANDBOX), "-D", f"WORK={work}", "-D", f"HOME={HOME}", *argv]
    proc = subprocess.Popen(cmd, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            env={**os.environ, "HF_HUB_OFFLINE": "1"})
    tail = []
    for line in proc.stdout:
        line = line.rstrip()
        tail = (tail + [line])[-60:]
        shown = line.split("\r")[-1].strip()
        if shown and not re.match(r"^\s*\d+\s+[a-z ]+$", shown):
            say(shown[-300:])
    proc.wait()
    peak = re.search(r"(\d+)\s+peak memory footprint", "\n".join(tail))
    return proc.returncode, (round(int(peak.group(1)) / 1e9, 1) if peak else None)


def prompt_for(n, name, look, inputs):
    """Words for one expression. The neutral portrait comes from the character picture; every
    other one is an edit of the neutral portrait (first reference) that changes only the face."""
    words = (inputs.get("words") or "").strip()
    who = f" They are {words.rstrip('.')}." if words else ""
    hidden = inputs.get("face") == "hidden"
    hide = (" The face is never shown: inside the hood or mask there is only deep shadow and the glowing eyes, no face, no skin."
            if hidden else "")
    acting = HIDDEN[name] if hidden else look
    style = STYLES[inputs.get("style", "anime")]
    if n == 0:
        return (f"Head-and-shoulders portrait of exactly the character in the reference image: the same face, hair, skin, make-up, "
                f"accessories and outfit, nothing added or changed.{who}{hide} Facing the viewer, the head large and centred, the top "
                f"of the head near the top edge and the shoulders at the bottom edge. Expression: {name}, {acting}. {style}, {BACKGROUND}. "
                f"No text, no border, one portrait only.")
    return (f"The same portrait as the first reference image: the same character, framing, size, position, light, style and "
            f"background, nothing else changed (the second reference image shows the character).{hide} Change only the "
            f"expression to: {name}, {acting}. No text, no border, one portrait only.")


def sheet(portraits, outdir):
    """The faceset (Studio's 1024 x 1024 grid) and a check sheet with each cell's expression."""
    grid = Image.new("RGB", (SIZE, SIZE), "black")
    edges = [round(SIZE * c / COLS) for c in range(COLS + 1)]      # 0, 341, 683, 1024
    ch = SIZE // ROWS
    for i, path in enumerate(portraits):
        c, r = i % COLS, i // COLS
        w = edges[c + 1] - edges[c]
        grid.paste(Image.open(path).convert("RGB").resize((w, ch), Image.LANCZOS), (edges[c], r * ch))
    grid.save(outdir / "faceset.png")
    check = grid.copy()
    draw = ImageDraw.Draw(check, "RGBA")
    for i, (name, _) in enumerate(EXPRESSIONS):
        x, y = edges[i % COLS], (i // COLS) * ch
        draw.rectangle((x, y, x + 150, y + 24), fill=(0, 0, 0, 160))
        draw.text((x + 6, y + 5), f"{i + 1} {name}", fill="white")
    check.save(outdir / "faceset-check.png")


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    repo, model_name, licence = MODELS[inputs.get("model", "flux2-klein-9b")]
    snap = cached(f"models--mflux-community--{repo}/snapshots/*")
    seed = int(inputs.get("seed", 7))
    work = Path(tempfile.mkdtemp(prefix="forge-faceset-"))
    portraits, timings = [], []
    try:
        character = flatten(inputs["character"], work / "character.png")
        for n, (name, look) in enumerate(EXPRESSIONS):
            refs = [character] if n == 0 else [work / f"01-{EXPRESSIONS[0][0]}.png", character]
            file = f"{n + 1:02d}-{name}.png"
            argv = [str(MFLUX / "mflux-generate-flux2-edit"), "--model", snap, "--base-model", repo.replace("-mflux-q4", ""),
                    "--prompt", prompt_for(n, name, look, inputs), "--width", str(DRAW_W), "--height", str(DRAW_H),
                    "--seed", str(seed + n), "--output", str(work / file), "--image-paths", *map(str, refs)]
            say(f"{n + 1}/12 {name} ({model_name}, seed {seed + n})")
            started = time.time()
            code, peak = engine_run(argv, work)
            if code != 0 or not (work / file).exists():
                raise SystemExit(f"{model_name} stopped with exit code {code} on {name}")
            if n == 0:
                shutil.copy(work / file, outdir / file)     # the neutral one stays in work as the next references
            else:
                shutil.move(str(work / file), outdir / file)
            portraits.append(outdir / file)
            timings.append({"expression": name, "seconds": round(time.time() - started, 1), "peak_gb": peak})
            say(f"{name} done in {timings[-1]['seconds']} s")
        sheet(portraits, outdir)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    files = ["faceset.png", "faceset-check.png"] + [p.name for p in portraits]
    print(json.dumps({"files": files, "data": {"model": model_name, "model_licence": licence, "format": "RPGJS Studio faceset 1024 x 1024, 3 x 4",
                                                "order": [e for e, _ in EXPRESSIONS], "style": inputs.get("style", "anime"),
                                                "face": inputs.get("face", "shown"), "pictures": timings}}))


main()
