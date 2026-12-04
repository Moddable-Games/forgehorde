"""Anime redraw: any picture redrawn by an anime SDXL model (image to image).
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md); weights come from the
local Hugging Face cache only.

Settings from the manga trial (2026-11-20/21): 28 steps, guidance 5, the
EulerAncestral scheduler, the fp16-fixed SDXL VAE, Animagine's quality tags.
Colour holds the subject up to about 0.55; manga up to about 0.75.

Anima (CircleStone Labs, tools/anima/lib.py) redraws with the same tags, look words and
negatives (as in the 2026-11-22 matched tests): "anima" is the aesthetic model with the Turbo
LoRA (10 steps), "anima-aesthetic" the aesthetic model alone (28 steps, guidance 5). It reads
long prompts in full and redraws at up to about 0.6 megapixels.
"""
import json
import os
import random
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")   # never download in a job; weights must be cached

import torch
from PIL import Image, ImageDraw

HUB = Path(os.environ.get("HF_HUB_CACHE", Path.home() / ".cache/huggingface/hub"))
QUALITY = "masterpiece, high score, great score, absurdres"
# tool.json's prompt counter (token_before, token_after) repeats QUALITY and the manga look's words: change both together.
NEGATIVE = ("lowres, bad anatomy, bad hands, text, error, missing fingers, extra digit, fewer digits, cropped, "
            "worst quality, low quality, low score, bad score, average score, signature, watermark, username, blurry")
LOOKS = {"colour": ("anime coloring, vivid colours", ""),
         "manga": ("monochrome, greyscale, manga, screentone, ink, lineart", "colour")}
# Spot colours for manga: hue in degrees (None = pure black and white).
SPOTS = {"none": None, "red": 0, "magenta": 315, "blue": 225, "cyan": 185, "green": 120, "gold": 45}
SPOT_TOLERANCE = 28   # degrees either side of the hue that stay coloured


def keep_spot(img, spot):
    """Everything grey except pixels near the spot colour's hue (and saturated enough to read as it)."""
    import numpy as np
    hsv = np.array(img.convert("HSV")).astype(np.int32)
    grey = np.array(img.convert("L").convert("RGB"))
    hue = SPOTS[spot]
    if hue is None:
        return Image.fromarray(grey)
    h = hsv[..., 0] * 360 // 255
    near = np.minimum(abs(h - hue), 360 - abs(h - hue)) <= SPOT_TOLERANCE
    keep = (near & (hsv[..., 1] > 70) & (hsv[..., 2] > 40))[..., None]
    return Image.fromarray(np.where(keep, np.array(img.convert("RGB")), grey).astype("uint8"))
COMPARE = (0.35, 0.55, 0.75, 0.85, 0.95)


def say(line):
    print(line, file=sys.stderr, flush=True)


def snapshot(repo):
    found = sorted((HUB / f"models--{repo.replace('/', '--')}" / "snapshots").glob("*"))
    if not found:
        raise SystemExit(f"{repo} is not in the local cache; download it once outside the job")
    return found[-1]


def load(model):
    from diffusers import AutoencoderKL, EulerAncestralDiscreteScheduler, StableDiffusionXLImg2ImgPipeline as Pipe
    kw = {"vae": AutoencoderKL.from_pretrained("madebyollin/sdxl-vae-fp16-fix", torch_dtype=torch.float16),
          "torch_dtype": torch.float16}
    if model == "animagine":
        pipe = Pipe.from_pretrained(str(snapshot("cagliostrolab/animagine-xl-4.0")), **kw)
    else:
        pipe = Pipe.from_single_file(str(snapshot("OnomaAIResearch/Illustrious-XL-v2.0") / "Illustrious-XL-v2.0.safetensors"),
                                     config=str(snapshot("stabilityai/stable-diffusion-xl-base-1.0")), **kw)
    pipe.scheduler = EulerAncestralDiscreteScheduler.from_config(pipe.scheduler.config)
    pipe.set_progress_bar_config(disable=True)
    return pipe.to("mps" if torch.backends.mps.is_available() else "cpu")


def fit(img):
    """The picture at about one megapixel, sides a multiple of 64, its own proportions."""
    scale = (1024 * 1024 / (img.width * img.height)) ** 0.5
    w, h = (max(512, round(side * scale / 64) * 64) for side in img.size)
    return img.resize((w, h), Image.LANCZOS)


def cut_off(pipe, prompt):
    """The words past the text encoder's 77-token window: the model never sees them."""
    ids = pipe.tokenizer(prompt).input_ids
    return pipe.tokenizer.decode(ids[76:-1]).strip(" ,") if len(ids) > 77 else ""


def sheet(rows, cols, cells, outdir):
    """Every picture of the run in one sheet: a row per model, a column per strength."""
    h, gap, head, side = 300, 8, 28, 120
    ims = {k: Image.open(outdir / f).convert("RGB") for k, f in cells.items()}
    w = max(round(im.width * h / im.height) for im in ims.values())
    out = Image.new("RGB", (side + len(cols) * (w + gap), head + len(rows) * (h + gap)), "white")
    d = ImageDraw.Draw(out)
    for c, s in enumerate(cols):
        d.text((side + c * (w + gap) + 4, 8), f"strength {s}", fill="black")
    for r, m in enumerate(rows):
        d.text((4, head + r * (h + gap) + h // 2), m, fill="black")
        for c, s in enumerate(cols):
            if (m, s) in ims:
                im = ims[(m, s)]
                out.paste(im.resize((round(im.width * h / im.height), h)), (side + c * (w + gap), head + r * (h + gap)))
    out.save(outdir / "compare.png")
    return "compare.png"


def row(model, look):
    """A sheet row's name: the model and the look it drew."""
    return f"{model}, {look}"


def anima():
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "anima"))
    import lib
    return lib


def as_list(v, default):
    return [x for x in (v if isinstance(v, list) else [v]) if x not in (None, "")] or [default]


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    # Every ticked model in every ticked look at every ticked strength (older callers send one of each, or compare: yes)
    models = as_list(i.get("model"), "animagine")
    strengths = list(COMPARE) if i.get("compare") == "yes" else [float(s) for s in as_list(i.get("strength"), 0.55)]
    looks = [l for l in as_list(i.get("look"), "colour") if l in LOOKS] or ["colour"]
    seed = int(i.get("seed", -1))
    seed = random.randrange(2 ** 31) if seed < 0 else seed
    spot_pick = i.get("spot", "red")

    def words(look):
        """Prompt, negative and spot colour for one look."""
        add, avoid = LOOKS[look]
        spot = spot_pick if look == "manga" else None
        if spot and spot != "none":
            add += f", spot colour, {spot}"
        negative = ", ".join(x for x in (NEGATIVE, avoid, i.get("avoid", "").strip()) if x)
        return f"{add}, {i['prompt']}, {QUALITY}", negative, spot

    image = Image.open(i["image"]).convert("RGB")

    files, cells, per_file, licences, cuts, loads = [], {}, [], set(), {}, []
    rows = [(m, l) for m in models for l in looks]
    say(f"{len(models)} model(s) x {len(looks)} look(s) x {len(strengths)} strength(s) = {len(rows) * len(strengths)} picture(s)")
    for model in models:
        setup = {"anima": "turbo-lora", "anima-aesthetic": "aesthetic"}.get(model)
        A = anima() if setup else None
        source = (A.fit if setup else fit)(image)
        started = time.time()
        say(f"loading {model}")
        pipe = A.load(setup) if setup else load(model)
        loads.append(round(time.time() - started, 1))
        say(f"loaded in {loads[-1]:.0f} s; redrawing at {source.width} x {source.height}, {' and '.join(looks)}, strengths {strengths}")
        if setup:
            licences.add(A.LICENCE)
        for look in looks:
            prompt, negative, spot = words(look)
            cut = "" if setup else cut_off(pipe, prompt)   # Anima's text encoder reads long prompts in full
            if cut:
                cuts[model if len(looks) == 1 else f"{model} {look}"] = cut
                say(f"{model} ({look}): the prompt is longer than the model reads (77 tokens); it never sees: {cut}")
            for s in strengths:
                t = time.time()
                if setup:
                    img = A.draw(pipe, setup, prompt, negative, seed, source.width, source.height, image=source, strength=s)
                else:
                    img = pipe(prompt=prompt, negative_prompt=negative, image=source, strength=s, num_inference_steps=28, guidance_scale=5.0,
                               generator=torch.Generator("cpu").manual_seed(seed)).images[0]
                if spot:
                    img = keep_spot(img, spot)
                name = f"redraw-{model}-{look}{'-' + spot if spot else ''}-{round(s * 100)}.png"
                img.save(outdir / name)
                files.append(name)
                cells[(row(model, look), s)] = name
                per_file.append({"file": name, "model": model, "look": look, "variant": f"{look}, strength {s}", "seed": seed, "seconds": round(time.time() - t, 1)})
                say(f"{model} {look} at strength {s} in {time.time() - t:.0f} s")
        del pipe   # one model in memory at a time
        if torch.backends.mps.is_available():
            torch.mps.empty_cache()
    if len(files) > 1:
        files.append(sheet([row(m, l) for m, l in rows], strengths, cells, outdir))

    print(json.dumps({"files": files, "data": {
        "model": " + ".join(models) if len(models) > 1 else models[0], "models": models,
        "model_licence": "; ".join(sorted(licences)) or None, "look": looks[0] if len(looks) == 1 else looks, "spot": spot_pick if "manga" in looks else None,
        "prompt_not_read": cuts.get(models[0]) if len(models) == 1 and len(looks) == 1 else (cuts or None),
        "strengths": strengths, "seed": seed, "images": per_file, "load_seconds": loads}}))


if __name__ == "__main__":
    main()
