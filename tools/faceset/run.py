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
# With the mouth covered (a respirator, a mask, a scarf) the mouth never shows: eyes, brows and head act.
MOUTH_COVERED = {
    "neutral": "calm eyes, relaxed brows, the head level", "tired": "heavy eyelids, the head drooping slightly",
    "thoughtful": "eyes looking aside, a hand raised near the chin of the mask", "happy": "smiling eyes creased at the corners, brows lifted",
    "playful": "a wink, one brow cocked, the head tilted", "relieved": "eyes softly closed, brows relaxed, shoulders lowered",
    "angry": "a hard frown, brows pulled down, glaring eyes, the head thrust forward", "annoyed": "narrowed eyes, flat brows",
    "suspicious": "one eyebrow raised, a side glance", "sad": "downcast eyes, brows raised in the middle, the head bowed",
    "terrified": "wide eyes, brows raised high, the head pulled back", "ashamed": "eyes looking down, the head bowed",
}
# With the eyes covered (a visor, goggles, dark glasses) the eyes never show: mouth, cheeks and head act.
EYES_COVERED = {
    "neutral": "a relaxed mouth, the head level", "tired": "a slack mouth, the head drooping", "thoughtful": "lips pressed, the head tilted aside, a hand near the chin",
    "happy": "a warm smile", "playful": "a cheeky lopsided grin, the head cocked", "relieved": "a soft smile, a sigh, shoulders lowered",
    "angry": "teeth bared, shouting, the head thrust forward", "annoyed": "a flat pressed mouth", "suspicious": "a crooked mouth, the head turned in a side glance",
    "sad": "a small frown, the head bowed", "terrified": "an open mouth, the head pulled back", "ashamed": "the head bowed, lips pressed",
}
# A full-face helmet or mask (mouth and eyes covered): the visor's glow, the head and the hands act.
FULL_COVER = {
    "neutral": "the visor glowing steadily, the head level", "tired": "the visor glow dimmed, the head drooping, shoulders slumped",
    "thoughtful": "the head tilted aside, a gloved hand raised to the chin of the helmet", "happy": "the visor glow bright, the head lifted, shoulders relaxed",
    "playful": "the head cocked to one side, a casual shrug", "relieved": "the shoulders dropped, the head tipped back slightly",
    "angry": "the visor glow blazing, the head thrust forward, a clenched fist raised", "annoyed": "the head turned slightly away, arms tense",
    "suspicious": "the head turned in a side glance", "sad": "the visor glow dim, the head bowed",
    "terrified": "the head pulled back, hands raised defensively", "ashamed": "the head bowed low, a hand on the back of the neck",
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


def keeps(inputs):
    """What must stay exactly the same in every portrait: the face covering and anything named under Always keep."""
    covered = inputs.get("covered", "none")
    parts = {"mouth": "the mask covering the nose and mouth stays on, fully covering them; the mouth is never shown",
             "eyes": "the visor or glasses covering the eyes stay on, fully covering them; the eyes are never shown",
             "both": "the helmet's visor is solid and opaque like a mirror (not see-through glass) and with the chin guard covers the whole face; no eyes, skin, nose or mouth ever show through it or below it"}.get(covered)
    extra = (inputs.get("keep") or "").strip().rstrip(".")
    said = "; ".join(x for x in (parts, extra) if x)
    return f" Keep exactly as in the reference: {said}." if said else ""


def acting_for(name, look, inputs):
    if inputs.get("face") == "hidden":
        return HIDDEN[name]
    return {"mouth": MOUTH_COVERED, "eyes": EYES_COVERED, "both": FULL_COVER}.get(inputs.get("covered", "none"), {}).get(name, look)


def prompt_for(n, name, look, inputs):
    """Words for one expression. The neutral portrait comes from the character picture; every
    other one is an edit of the neutral portrait alone (the only reference), changing only the expression,
    so the character picture cannot pull the face, gender or covering back to something else."""
    words = (inputs.get("words") or "").strip()
    who = f" They are {words.rstrip('.')}." if words else ""
    hidden = inputs.get("face") == "hidden"
    hide = (" The face is never shown: inside the hood or mask there is only deep shadow and the glowing eyes, no face, no skin."
            if hidden else "")
    keep = keeps(inputs)
    acting = acting_for(name, look, inputs)
    style = STYLES[inputs.get("style", "anime")]
    if n == 0:
        return (f"Head-and-shoulders portrait of exactly the character in the reference image: the same face, hair, skin, make-up, "
                f"accessories and outfit, nothing added or changed.{who}{hide}{keep} Facing the viewer, the head large and centred, the top "
                f"of the head near the top edge and the shoulders at the bottom edge. Expression: {name}, {acting}. {style}, {BACKGROUND}. "
                f"No text, no border, one portrait only.")
    return (f"The same portrait as the reference image: the same person (same gender, age and features), the same mask, visor, "
            f"helmet, hair and outfit, the same framing, size, position, light, style and background, nothing else changed.{hide}{keep} "
            f"Change only the expression to: {name}, {acting}. No text, no border, one portrait only.")


CHECK_MODEL = "qwen2.5vl:7b"


def head_crop(path, out):
    """The head enlarged: portraits are head-and-shoulders, the head in the top middle. A face behind glass
    is too faint for the model at the whole picture's size."""
    im = Image.open(path).convert("RGB")
    w, h = im.size
    im.crop((int(w * 0.22), 0, int(w * 0.78), int(h * 0.62))).save(out)
    return out


def ask_vision(question, paths):
    """YES/NO answers from the local vision model (Ollama), one per line, for the pictures given."""
    import base64
    import io
    import urllib.request
    imgs = []
    for path in paths:
        im = Image.open(path).convert("RGB")
        im.thumbnail((640, 640))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=90)
        imgs.append(base64.b64encode(buf.getvalue()).decode())
    body = {"model": CHECK_MODEL, "stream": False, "keep_alive": inputs_keep_alive(), "options": {"temperature": 0},
            "messages": [{"role": "user", "content": question, "images": imgs}]}
    req = urllib.request.Request("http://127.0.0.1:11434/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        answer = json.load(r)["message"]["content"]
    return [("YES" if "YES" in l else "NO") for l in answer.upper().splitlines() if "YES" in l or "NO" in l]


def inputs_keep_alive():
    return os.environ.get("FACESET_CHECK_KEEP", "0")      # 0: the vision model leaves memory before Klein loads again


def check(neutral, candidate, inputs):
    """Is the covering still on, and is it the same person? Returns (ok, note).
    Questions about the new picture are asked about it alone (with two pictures the model mixes them up);
    only "same person" compares the two."""
    alone, pair = [], []
    covered = inputs.get("covered", "none")
    if inputs.get("face") == "hidden":
        alone.append(("Can you see a human face, skin, a nose or a mouth?", "NO"))
    if covered == "mouth":
        alone.append(("Can you see the person's lips, teeth or mouth, even faintly?", "NO"))
        alone.append(("Is the person wearing a mask over the lower face?", "YES"))
    if covered == "eyes":
        alone.append(("Can you see the person's eyes or eyebrows, even faintly through the visor or glasses?", "NO"))
    if covered == "both":
        alone.append(("Can you see any eyes, eyebrows, a nose, lips, a mouth or facial skin, even faintly through a visor or below it?", "NO"))
    if inputs.get("keep"):
        alone.append((f"Does the picture show {inputs['keep']}?", "YES"))
    if neutral is not None and inputs.get("face") != "hidden" and covered != "both":
        pair.append(("Do the two pictures show the same person, with the same apparent gender and age?", "YES"))
    failed = []
    try:
        head = head_crop(candidate, Path(candidate).with_name("check-head.png"))
        for rules, paths, intro in ((alone, [head], "A close-up of a character's head."),
                                    (pair, [neutral, candidate], "Two portraits of a character.")):
            if not rules:
                continue
            q = (f"{intro} Answer each question with YES or NO only, one answer per line, in order.\n"
                 + "\n".join(f"{i + 1}. {r}" for i, (r, _) in enumerate(rules)))
            got = ask_vision(q, paths)
            failed += [r for (r, want), a in zip(rules, got) if a != want]
            if len(got) < len(rules):
                failed.append("the check gave too few answers")
    except Exception as e:                      # no vision model: keep the picture, say it was not checked
        return True, f"not checked ({e.__class__.__name__})"
    return (not failed), ("; ".join(failed) if failed else "passed")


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
        checks = []
        tries = int(inputs.get("tries", 3))
        for n, (name, look) in enumerate(EXPRESSIONS):
            refs = [character] if n == 0 else [work / f"01-{EXPRESSIONS[0][0]}.png"]
            file = f"{n + 1:02d}-{name}.png"
            started, peak, note = time.time(), 0, ""
            for attempt in range(tries):
                s_ = seed + n + 100 * attempt
                argv = [str(MFLUX / "mflux-generate-flux2-edit"), "--model", snap, "--base-model", repo.replace("-mflux-q4", ""),
                        "--prompt", prompt_for(n, name, look, inputs), "--width", str(DRAW_W), "--height", str(DRAW_H),
                        "--seed", str(s_), "--output", str(work / file), "--image-paths", *map(str, refs)]
                say(f"{n + 1}/12 {name} ({model_name}, seed {s_}{', try ' + str(attempt + 1) if attempt else ''})")
                code, peak = engine_run(argv, work)
                if code != 0 or not (work / file).exists():
                    raise SystemExit(f"{model_name} stopped with exit code {code} on {name}")
                if inputs.get("check", "on") == "off":
                    note = "not checked"
                    break
                ok, note = check(None if n == 0 else work / f"01-{EXPRESSIONS[0][0]}.png", work / file, inputs)
                say(f"  check: {note}")
                if ok:
                    break
                if attempt < tries - 1:
                    shutil.move(str(work / file), work / f"rejected-{name}-{attempt + 1}.png")
            checks.append({"expression": name, "check": note, "seed": s_})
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
                                                "face": inputs.get("face", "shown"), "covered": inputs.get("covered", "none"),
                                                "keep": inputs.get("keep", ""), "checks": checks, "pictures": timings}}))


if __name__ == "__main__":   # the Talking rig tool imports the Klein helpers
    main()
