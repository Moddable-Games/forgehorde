"""Talking rig: a See-through result (Layers for animation) rigged by Catchlight into a puppet
that blinks, turns its head and speaks with nine real mouth shapes.

1. The mouth: See-through's mouth layer says where the mouth is. A face with no human mouth
   there (a mask's grille, a visor, a speaker, a beak), or Mouth: light, keeps the picture's own
   face, and Klein draws its speaking part lit three ways and its eyes closed; those go over the
   face as parts the visemes and the blink show (lights.py). Mouth: none draws nothing, and
   Talking clip makes the face speak through motion.
2. The mouths: FLUX.2 Klein redraws the character's portrait eight times, changing only the
   mouth (closed happy and sad; half open neutral, happy and sad; "ee", "oh" and "ah"); the
   neutral portrait is the closed mouth. Every portrait keeps the same framing, so mouths.py cuts
   each from the same box and lays them out as Catchlight's mouth sheet (1536 x 1024, 3 x 3, on
   plain skin patches). A sheet given as an input (an edited one) is used instead.
3. The check: Catchlight's own sheet reader (catchlight-auto-rig mouthsheet.rs) measures every
   mouth against the closed one: widths, the order round < half < wide, open taller than half,
   the three half-open mouths alike. Its refusal names the mouths at fault; only those are drawn
   again with other seeds (a closed line too faint to measure makes every other mouth look too
   wide, so then the closed mouth itself is drawn). After TRIES rounds the run stops with the
   reasons: a rig without mouth shapes is never handed out as a talking rig.
4. The rig: catchlight-editor rig (MIT / Apache 2.0, npm @catchlight/editor in
   .cache/envs/catchlight) turns the layered PSD and the sheet into a .clm model: meshes, head and
   body turns, blinks with drawn closed eyes, hair motion, and mouth shapes the player's lip sync
   picks from a voice.

Reads {"inputs", "outdir"} on stdin (docs/PLUGINS.md); prints {files, data}.
"""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lights  # noqa: E402
import mouths  # noqa: E402  (beside this script; run.py runs with python -I)

ROOT = HERE.parents[1]
CATCHLIGHT = ROOT / ".cache" / "envs" / "catchlight-0.6" / "node_modules" / ".bin" / "catchlight-editor"
CLI = ROOT / ".cache" / "envs" / "catchlight-cli-0.6" / "bin" / "catchlight-cli"
TALK = HERE / "talk" / "target" / "release" / "catchlight-talk"

# the faceset tool's Klein helpers (sandboxed engine, model lookup, log), shared rather than copied
_spec = importlib.util.spec_from_file_location("faceset_run", HERE.parent / "faceset" / "run.py")
faceset = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(faceset)
say = faceset.say

# How each mouth looks, in the words of Catchlight's own sheet prompt (mouthsheet.rs).
SHAPES = {
    "closed_happy": "lips closed in a gentle smile, the corners gently raised, no teeth",
    "closed_sad": "lips closed, the corners gently lowered, no teeth",
    "half": "mouth half open in the middle of a word, a moderate opening, relaxed corners, the upper teeth just showing",
    "half_happy": "mouth half open in the middle of a word with the corners gently raised, the same moderate opening, talking, not laughing",
    "half_sad": "mouth half open in the middle of a word with the corners gently lowered, the same moderate opening, talking, not crying",
    "wide": "saying \"ee\": the lips stretched wide sideways, a shallow narrow opening, the teeth showing",
    "round": "saying \"oh\": the lips pushed into a small round O, narrower than the closed mouth, a dark round opening",
    "open": "saying \"ah\": the mouth fully open, a tall dark opening with the tongue low, the jaw dropped, neutral, not shouting",
}
# Only drawn when Catchlight cannot read the portrait's own closed mouth (a faint or broken line).
CLOSED = "lips gently closed and relaxed, neutral, one clear unbroken line between the lips from corner to corner, no teeth"
ORDER = ["closed", *SHAPES]

TRIES = 3   # rounds of redrawing the mouths Catchlight refused, after the first drawing

# Said to Klein on a redraw, for the way Catchlight found the mouth wrong (see blame).
HINTS = {
    "wider": "The mouth no wider than the mouth in the reference image: the corners stay where they are.",
    "narrower": "The mouth as wide as the mouth in the reference image, from corner to corner.",
    "taller": "A big, tall opening: clearly taller than a half-open mouth.",
}


def prompt_for(shape, hint=""):
    look = CLOSED if shape == "closed" else SHAPES[shape]
    if hint:
        look += ". " + HINTS[hint]
    return ("The same portrait as the reference image: the same person, face, glasses, hair, hands, outfit, framing, size, "
            "position, light, style and background, nothing else changed. The eyes, eyebrows and head stay exactly as they are. "
            f"Change only the mouth: {look}. The mouth seen straight from the front. No text, no border, one portrait only.")


def source_folder(path):
    """The See-through job folder from any of its files (layers.jpg, reconstruction.png...)."""
    folder = Path(path).resolve().parent
    if not (folder / "layers.psd").exists():
        raise SystemExit("Pick a file from a Layers for animation (See-through) result: its layers.psd is rigged.")
    return folder


def draw_mouths(portrait, work, inputs, shapes, attempt=0, hints=None, prompts=None):
    """Mouth portraits, each a Klein edit of the neutral portrait alone. A redraw (attempt 1, 2...)
    uses other seeds, so a refused mouth is not drawn the same way again. `prompts` ({name:
    prompt}) draws other edits the same way (lights.py: lit states, closed eyes)."""
    repo, model_name, licence = faceset.MODELS[inputs.get("model", "flux2-klein-9b")]
    snap = faceset.cached(f"models--mflux-community--{repo}/snapshots/*")
    seed = int(inputs.get("seed", 11)) + 100 * attempt
    w, h = (v // 16 * 16 for v in mouths.load(portrait).size)
    drawn, timings = {}, []
    for i, shape in enumerate(shapes):
        n = seed + (i if prompts else ORDER.index(shape))
        out = work / f"mouth-{shape}.png"
        out.unlink(missing_ok=True)   # mflux never overwrites: it would save the redraw as mouth-<shape>_1.png
        started = time.time()
        say(f"{i + 1}/{len(shapes)} {shape.replace('_', ' ')} ({model_name}, seed {n})")
        argv = [str(faceset.MFLUX / "mflux-generate-flux2-edit"), "--model", snap, "--base-model", repo.replace("-mflux-q4", ""),
                "--prompt", prompts[shape] if prompts else prompt_for(shape, (hints or {}).get(shape, "")), "--width", str(w), "--height", str(h),
                "--seed", str(n), "--output", str(out), "--image-paths", str(portrait)]
        code, peak = faceset.engine_run(argv, work)
        if code != 0 or not out.exists():
            raise SystemExit(f"{model_name} stopped with exit code {code} on {shape}")
        drawn[shape] = out
        timings.append({"file": out.name, "seed": n, "seconds": round(time.time() - started, 1), "peak_gb": peak})
    return drawn, timings, model_name, licence


def blame(complaint):
    """The mouths Catchlight's sheet reader faults, from its refusal (mouthsheet.rs doubts() and
    expression_guides.rs check()). Empty when the refusal names no mouth."""
    faulted = set()
    widths = [(name, float(v)) for name, v in re.findall(r"(\w+) is ([\d.]+) of the closed mouth's width", complaint)]
    too_wide = [n for n, v in widths if v > 1]
    too_narrow = [n for n, v in widths if v < 1]
    # most mouths off the same way, or one past three closed mouths: the closed mouth was misread
    if "between zero and three closed mouths wide" in complaint or max(len(too_wide), len(too_narrow)) >= 3:
        faulted.add("closed")
    else:
        faulted.update(n for n, _ in widths)
    if "not in order of width" in complaint:
        faulted.update(("round", "half", "wide"))
    if "open is not taller than half" in complaint:
        faulted.add("open")
    if "wide is not shallower than open" in complaint:
        faulted.add("wide")
    if "half-open mouths differ" in complaint:
        faulted.update(("half_happy", "half_sad"))
    faulted.update(re.findall(r"(\w+): upper edge seen", complaint))
    return [n for n in ORDER if n in faulted]


def hints_for(complaint):
    """What to say to Klein about each mouth Catchlight measured wrong (HINTS)."""
    hints = {}
    for name, v in re.findall(r"(\w+) is ([\d.]+) of the closed mouth's width", complaint):
        hints[name] = "wider" if float(v) > 1 else "narrower"
    if "open is not taller than half" in complaint:
        hints["open"] = "taller"
    return hints


def rig(psd, out, sheet=None):
    """catchlight-editor rig; returns Catchlight's complaint about the sheet, or "" when rigged."""
    argv = [str(CATCHLIGHT), "rig", str(psd), "-o", str(out)] + (["--mouth-sheet", str(sheet)] if sheet else [])
    proc = subprocess.run(argv, capture_output=True, text=True)
    if proc.returncode == 0:
        return ""
    text = (proc.stderr or proc.stdout).strip()
    if sheet and "mouth" in text:
        return text.splitlines()[-1].removeprefix("Error: ").removeprefix("unreadable mouth sheet: ")
    raise SystemExit("Catchlight could not rig these layers: " + text[-400:])


def still(rigged, out, height=1024, pad=0.05):
    """The rig at rest as a picture (rig.png): the result's thumbnail, and the picture Talking clip
    is given to find the rig. catchlight-cli render, framed on the character's bounds."""
    if not CLI.exists():
        return False
    proc = subprocess.run([str(CLI), "bounds", str(rigged)], capture_output=True, text=True)
    if proc.returncode != 0:
        return False
    (x0, y0), (x1, y1) = json.loads(proc.stdout)["overall"].values()
    w, h = (x1 - x0) * (1 + 2 * pad), (y1 - y0) * (1 + 2 * pad)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rect = f"{cx - w / 2:.3f},{cy - h / 2:.3f},{w:.3f},{h:.3f}"
    return subprocess.run([str(CLI), "render", str(rigged), "--rect", rect, "--scale", f"{height / h:.6f}",
                           "-o", str(out)], capture_output=True).returncode == 0


# Catchlight's reader's width range for each mouth, against the closed one (mouthsheet.rs doubts()).
WIDTH_RANGE = {"closed_happy": (0.75, 1.45), "closed_sad": (0.75, 1.45),
               "half": (0.45, 1.5), "half_happy": (0.45, 1.5), "half_sad": (0.45, 1.5), "open": (0.45, 1.5)}


def width_fixes(complaint):
    """When the only faults are mouths a little too wide or narrow (up to a quarter past the
    range), how much to scale each across so it fits: {name: factor}. None when anything else is
    wrong, or a mouth is far off (then it is drawn again)."""
    found = re.findall(r"(\w+) is ([\d.]+) of the closed mouth's width", complaint)
    rest = re.sub(r"\w+ is [\d.]+ of the closed mouth's width", "", complaint).replace(",", "").strip()
    if not found or rest:
        return None
    fixes = {}
    for name, ratio in found:
        ratio = float(ratio)
        lo, hi = WIDTH_RANGE.get(name, (0.45, 1.5))
        if ratio > hi * 1.25 or ratio < lo * 0.8:
            return None
        fixes[name] = (hi * 0.93 if ratio > hi else lo * 1.07) / ratio
    return fixes


def has_mouth(folder, size, wanted):
    """False for a face with no human mouth: asked for (wanted == "none") or See-through found
    none (an empty mouth layer under a mask or visor)."""
    if wanted == "none":
        return False
    try:
        mouths.mouth_from_layers(folder / "work" / "character" / "mouth.png", size)
        return True
    except (FileNotFoundError, ValueError):
        return False


def no_human_mouth(inputs, folder, psd, rigged, outdir, portrait_src, size, data):
    """A face whose mouth is a light, a grille, a visor or a beak, or is hidden (lights.py): the
    picture's own face; with Mouth: light (or found none), Klein draws the speaking part lit three
    ways and the eyes closed, laid over the face for the visemes and the blink. Mouth: none draws
    nothing: the face is the picture's, and Talking clip speaks through motion."""
    layers = folder / "work" / "character"
    say("No human mouth to rig: the face keeps the picture's own look (Catchlight's drawn face, eyes and brows set aside).")
    rig(psd, rigged)
    base, hidden = lights.photo_face(rigged, layers, CLI, TALK)
    data.update(mouth="none", face="picture", drawn_parts_hidden=hidden)
    files = ["rig.clm"]
    if inputs.get("mouth", "auto") != "none":
        work = Path(tempfile.mkdtemp(prefix="forge-talking-rig-"))
        try:
            portrait = work / "portrait.png"
            shutil.copy(portrait_src, portrait)
            prompts = lights.state_prompts((inputs.get("feature") or "").strip())
            say("Drawing the speaking part lit three ways, and the eyes closed for the blink...")
            drawn, timings, model_name, licence = draw_mouths(portrait, work, inputs, list(prompts), prompts=prompts)
            pictures = {"closed": mouths.load(portrait)}
            pictures.update({k: mouths.load(v, size) for k, v in drawn.items()})
            side = Image.open(layers / "head.png").width
            overlays = lights.cut(pictures, layers, size, side, outdir)
            restored = lights.restore(layers, size, side, outdir)
            visemes = lights.speak_with_lights(rigged, base, overlays, CLI, TALK, work, restored)
            if restored:
                files.append(restored.name)
                data["restored"] = "See-through repainted part of the face; the picture's own pixels lie over it"
            for k, v in drawn.items():
                shutil.copy(v, outdir / v.name)
            files += [p.name for p in overlays.values()] + [v.name for v in drawn.values()]
            data.update(model=model_name, model_licence=licence, images=timings,
                        lights=sorted(k for k in overlays if k.startswith("light_")),
                        blink="eyes_closed" in overlays, visemes=len(visemes),
                        mouth="light" if visemes else "none")
            say(f"Speaking lights: {', '.join(sorted(overlays)) or 'none found'}; "
                + (f"{len(visemes)} visemes light them" if visemes else "no visemes: Talking clip speaks through motion"))
        finally:
            shutil.rmtree(work, ignore_errors=True)
    if still(rigged, outdir / "rig.png"):
        files.insert(0, "rig.png")
    return {"files": files, "data": data}


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    outdir.mkdir(parents=True, exist_ok=True)
    folder = source_folder(inputs["layers"])
    psd, rigged = folder / "layers.psd", outdir / "rig.clm"
    portrait_src = folder / "work" / "character.png"          # the picture See-through split
    if not portrait_src.exists():
        raise SystemExit("This See-through result has no source picture (work/character.png) to draw mouths from.")
    size = mouths.load(portrait_src).size
    data = {"rigger": "Catchlight 0.6.0 (MIT or Apache 2.0)"}

    wanted = inputs.get("mouth", "auto")
    if not inputs.get("mouth_sheet") and (wanted in ("light", "none") or not has_mouth(folder, size, wanted)):
        print(json.dumps(no_human_mouth(inputs, folder, psd, rigged, outdir, portrait_src, size, data)))
        return

    files = []
    sheet = outdir / "mouth-sheet.png"
    work = Path(tempfile.mkdtemp(prefix="forge-talking-rig-"))
    try:
        if inputs.get("mouth_sheet"):
            shutil.copy(inputs["mouth_sheet"], sheet)
            say("Using the mouth sheet given; nothing drawn. Rigging with Catchlight...")
            complaint = rig(psd, rigged, sheet)
            if complaint:
                raise SystemExit(f"Catchlight refused the mouth sheet given: {complaint}. "
                                 "Fix those mouths and run again, or leave the sheet out to draw new ones.")
        else:
            portrait = work / "portrait.png"
            shutil.copy(portrait_src, portrait)                # inside the engine's sandbox
            pictures = {"closed": mouths.load(portrait)}
            mouth = mouths.mouth_from_layers(folder / "work" / "character" / "mouth.png", size)
            box = mouths.crop_box(mouth, size)
            cover = mouths.cover_from_layers(folder / "work" / "character", size)
            todo, timings, hints, widths = list(SHAPES), [], {}, {}
            for attempt in range(TRIES + 1):
                drawn, took, model_name, licence = draw_mouths(portrait, work, inputs, todo, attempt, hints)
                timings += took
                for shape, path in drawn.items():
                    pictures[shape] = mouths.load(path, size)
                    shutil.copy(path, outdir / path.name)
                    if path.name not in files:
                        files.append(path.name)
                if "closed" in drawn:
                    widths = {}   # a new closed mouth: every width is measured against it afresh
                mouths.sheet(pictures, box, mouth, sheet, cover, widths)
                mouths.check(pictures, box, mouth, outdir / "mouth-check.jpg")
                say("Rigging with Catchlight...")
                complaint = rig(psd, rigged, sheet)
                fixes = width_fixes(complaint) if complaint else None
                if fixes:
                    # only widths a little off: scale those mouths across rather than draw them again
                    say(f"Catchlight refused the sheet: {complaint}. Fitting the width of "
                        + ", ".join(f"{k.replace('_', ' ')} (x{v:.2f})" for k, v in fixes.items()))
                    for k, v in fixes.items():
                        widths[k] = widths.get(k, 1.0) * v
                    mouths.sheet(pictures, box, mouth, sheet, cover, widths)
                    complaint = rig(psd, rigged, sheet)
                if not complaint:
                    break
                say(f"Catchlight refused the sheet: {complaint}")
                todo, hints = blame(complaint), hints_for(complaint)
                if not todo or attempt == TRIES:
                    rigged.unlink(missing_ok=True)
                    raise SystemExit(
                        f"Catchlight could not read the mouths after {attempt + 1} drawings: {complaint}. "
                        "The sheet and its check picture are in the results: fix the faulted mouths and run again with "
                        "the sheet, or choose Mouth: none if this face has no human mouth.")
                say(f"Drawing again with other seeds: {', '.join(t.replace('_', ' ') for t in todo)}")
            data.update(model=model_name, model_licence=licence, images=timings, drawings=attempt + 1,
                        **({"widths_fitted": {k: round(v, 3) for k, v in widths.items()}} if widths else {}))
            files.insert(0, "mouth-check.jpg")
        say("Rig made with the nine mouths")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    shown = ["rig.png"] if still(rigged, outdir / "rig.png") else []
    print(json.dumps({"files": ["rig.clm", "mouth-sheet.png"] + shown + files, "data": {**data, "mouth": "sheet"}}))


if __name__ == "__main__":
    main()
