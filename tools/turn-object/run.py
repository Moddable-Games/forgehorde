"""Turn an object: one picture in, the same object from a new angle out.
Reads {"inputs", "outdir"} on stdin (docs/PLUGINS.md); prints {files, data}.

1. TripoSR (MIT; checkout in .cache/envs/src/TripoSR, venv .cache/envs/triposr = runtime
   "triposr") works out the object's shape from the picture and draws it turned, straight
   from its own 3D representation (sharper than rendering the mesh). One view only.
2. FLUX.2 Klein 4B redraws that view through the image-models tool (its sandbox and
   runner), with picture 1 = the original and picture 2 = the turned view.

What keeps Klein to the angle (tested 2026-11-20, three seeds each): the prompt names
picture 2 as the thing to redraw, and says the angle in words as well. Without the turned
view Klein gets the broad view right but mirrors the direction, picks its own camera
height and drifts towards a generic object; without the words, unusual views (head-on)
fall back to a standard three-quarter.
"""
import gc
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

os.environ.setdefault("HF_HUB_OFFLINE", "1")
FORGE = Path(__file__).resolve().parents[2]
TRIPOSR = FORGE / ".cache" / "envs" / "src" / "TripoSR"
IMAGE_TOOL = FORGE / "tools" / "image-models" / "run.py"
MFLUX_PY = Path(os.environ.get("FORGE_MFLUX_BIN", Path.home() / ".local/share/forge/mflux-venv/bin")) / "python"
STEP = 15          # turns are whole multiples of this; TripoSR cameras are spaced by it
VIEW_PX = 512

# turn -> (which end comes towards the viewer, where it sits, which side is seen)
TURNS = {
    30: ("right", "lower right", "near"), 45: ("right", "lower right", "near"), 90: ("right", None, None),
    135: ("right", "lower left", "far"), 180: (None, None, "far"), 225: ("left", "lower right", "far"),
    270: ("left", None, None), 315: ("left", "lower left", "near"), 330: ("left", "lower left", "near"),
}
HEIGHTS = {0: "at eye level", 20: "seen from slightly above", 35: "seen from well above"}


def say(line):
    print(line, file=sys.stderr, flush=True)


def prepare(src, dest, fill=0.85, size=VIEW_PX):
    """TripoSR input: the object trimmed and centred on mid grey, filling 85 % (as its own
    preprocessing). An opaque picture has its near-white background taken out."""
    im = Image.open(src).convert("RGBA")
    a = np.array(im)
    if a[..., 3].min() == 255:
        a[a[..., :3].min(axis=2) > 240, 3] = 0
        im = Image.fromarray(a)
    box = im.getbbox()
    if not box:
        raise SystemExit("The picture is empty once its background is taken out")
    im = im.crop(box)
    k = fill * size / max(im.size)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (127, 127, 127, 255))
    out.alpha_composite(im, ((size - im.width) // 2, (size - im.height) // 2))
    out.convert("RGB").save(dest)
    return im


def is_pixel_art(src):
    """Small pictures with few colours are pixel art: the redraw is asked to stay crisp."""
    im = Image.open(src).convert("RGBA")
    colours = len(set(im.getdata()))
    return max(im.size) <= 400 or colours <= 256


def turned_view(src, dest, turn, height):
    sys.path.insert(0, str(TRIPOSR))
    import torch
    from tsr.system import TSR
    from tsr.utils import get_spherical_cameras
    say("TripoSR: working out the shape")
    model = TSR.from_pretrained("stabilityai/TripoSR", config_name="config.yaml", weight_name="model.ckpt")
    model.renderer.set_chunk_size(8192)
    with torch.no_grad():
        codes = model([Image.open(src).convert("RGB")], device="cpu")
        say(f"TripoSR: drawing the view turned {turn} degrees")
        rays_o, rays_d = get_spherical_cameras(360 // STEP, height, 1.9, 40.0, VIEW_PX, VIEW_PX)
        i = turn // STEP
        image = model.renderer(model.decoder, codes[0], rays_o[i], rays_d[i])
    Image.fromarray((image.clamp(0, 1).cpu().numpy() * 255).astype(np.uint8)).save(dest)
    del model, codes
    gc.collect()


def angle_words(subject, right_end, turn, height):
    right = right_end.strip() or f"the right-hand end of the {subject} in picture 1"
    left = f"the end opposite {right_end.strip()}" if right_end.strip() else f"the left-hand end of the {subject} in picture 1"
    end, place, side = TURNS[turn]
    name = right if end == "right" else left
    if end and not place:
        words = f"{name} faces the viewer straight on, the {subject} symmetric left to right, neither long side visible"
    elif end:
        words = f"{name} comes towards the viewer, at the {place}"
        if side == "far":
            words += f", seen from the far side of the {subject}"
    else:
        words = f"seen from the far side, mirrored, so {right} is now on the left"
    return f"{words}, {HEIGHTS[height]}"


def soften(view, dest, radius=7):
    """The turned view with its inside blurred and its outline kept: TripoSR's blotches
    (a dark patch on a bonnet) are otherwise copied by Klein as markings."""
    from PIL import ImageFilter
    im = Image.open(view).convert("RGB")
    a = np.asarray(im).astype(np.int16)
    solid = Image.fromarray(((a.min(axis=2) < 235) * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(5))
    soft = im.filter(ImageFilter.GaussianBlur(radius))
    Image.composite(soft, im, solid).save(dest)
    return dest


def redraw(inputs, original, view, outdir, prompt):
    job = {"inputs": {"prompt": prompt, "model": "flux2-klein-4b", "reference": str(original), "reference2": str(view),
                      "shape": "square", "seed": int(inputs.get("seed", 7)), "count": int(inputs.get("count", 3))},
           "outdir": str(outdir)}
    r = subprocess.run([str(MFLUX_PY), str(IMAGE_TOOL)], input=json.dumps(job), stdout=subprocess.PIPE, text=True)
    if r.returncode:
        raise SystemExit("FLUX.2 Klein stopped before finishing (see the log above)")
    return json.loads(r.stdout.strip().splitlines()[-1])


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    subject = i["subject"].strip()
    turn, height = int(i.get("turn", 45)), int(i.get("height", 20))
    if turn not in TURNS or height not in HEIGHTS:
        raise SystemExit("Pick a turn and a camera height from the lists")
    look = i.get("look", "same")
    work = outdir / ".work"
    work.mkdir(exist_ok=True)
    started = time.time()
    prepare(i["picture"], work / "input.png")
    turned_view(work / "input.png", outdir / "view.png", turn, height)
    view_s = round(time.time() - started, 1)
    data = {"turn": turn, "camera_height": height, "look": look, "view_seconds": view_s}
    files = ["view.png"]
    if look != "view":
        angle = angle_words(subject, i.get("right_end", ""), turn, height)
        details = i.get("details", "").strip()
        keep = f" ({details})" if details else ""
        if look == "photo":
            prompt = (f"Redraw the {subject} from picture 2 at exactly picture 2's angle and perspective ({angle}) as a "
                      f"photorealistic studio photo, with the colours and details of picture 1{keep}. "
                      f"Whole {subject} in frame, plain white background, soft studio light")
        else:
            crisp = "Crisp pixel art, " if is_pixel_art(i["picture"]) else ""
            prompt = (f"Redraw the {subject} from picture 2 at exactly picture 2's angle and perspective ({angle}), in the "
                      f"exact art style, palette, outlines and details of picture 1{keep}. "
                      f"{crisp}whole {subject} in frame, plain white background, no text")
        say("FLUX.2 Klein: redrawing the turned view")
        result = redraw(i, i["picture"], soften(outdir / "view.png", work / "view-soft.png"), outdir, prompt)
        images = []
        for img in result["data"]["images"]:
            name = f"turned-{img['seed']}.png"
            (outdir / img["file"]).rename(outdir / name)
            images.append({**img, "file": name})
            files.insert(len(images) - 1, name)
        data.update(prompt=prompt, images=images, model="TripoSR + FLUX.2 Klein 4B",
                    model_licence="TripoSR MIT; FLUX.2 Klein 4B Apache 2.0")
    print(json.dumps({"files": files, "data": data}))


if __name__ == "__main__":
    main()
