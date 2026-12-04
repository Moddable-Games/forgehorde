"""Faces without a human mouth: a mask's LED grille, a visor bar, a speaker, a beak.

Catchlight's rigger is made for drawn (anime-style) faces: it replaces the face with a soft skin
base and draws the eyes and mouth as parts over it. On a masked or photographic face that loses
the face (a painted mark, the mask itself) and gives blank drawn eyes. So for these faces:

1. The face is the picture's own: See-through's head layer goes back into the face part, and the
   drawn eye and brow parts are hidden (the eyes and brows are in the photo).
2. The blink is a picture: Klein draws the portrait with the eyes closed, and that goes over the
   face, following the rig's own eye_left_open (shown as the eyes close).
3. The speech is light (or an opening): Klein draws the portrait with the speaking part half
   active, fully active and in a small round pattern; each is cut where it differs from the
   neutral portrait and laid over the face as its own part (catchlight-talk light), shown by its
   own param. Visemes set those params the way Catchlight's standard visemes open a mouth
   (STANDARD), so the player's lip sync and Talking clip light the face as they would move lips.
"""
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

import mouths

FEATURE = "the part of the face that speaks in place of a mouth (a mask's grille or lights, a visor, a speaker, a beak)"

# Klein's prompts, after "Change only ..."; the neutral portrait is the rest state.
STATES = {
    "half": "it is half active, as in the middle of a word: lit at half strength, or half open",
    "full": "it is fully active, as on a loud open \"ah\": at full brightness, or fully open",
    "round": "it is active in a small round pattern at its centre, as on \"oh\": only its middle lit, or a small round opening",
}
EYES_CLOSED = "both eyes gently closed, as in the middle of a blink, the eyelids relaxed; nothing else changed"

# Catchlight 0.5.0's standard visemes as mouth opening and width (catchlight-cli viseme list on a
# rig with a mouth sheet, 2026-12-03): the lights follow the same table.
STANDARD = {
    "ae": (0.925, 0.9), "aa": (1.0, 0.9), "ao": (0.7, -0.15), "eh": (0.425, 0.0), "er": (0.4, 0.0),
    "iy": (0.275, -0.3), "uw": (0.5, -0.1), "ow": (0.4, -0.15), "aw": (0.95, 0.9), "oy": (0.725, -0.05),
    "ay": (1.0, 0.95), "hh": (0.375, -0.05), "rr": (0.425, -0.55), "ll": (0.425, -0.15), "ss": (0.275, -0.15),
    "sh": (0.6, -0.2), "th": (0.425, 0.0), "ff": (0.25, -0.4), "dd": (0.425, -0.05), "kk": (1.0, 0.95),
    "pp": (0.0, 0.0),
}

# The drawn eye and brow parts Catchlight adds over the face (by name prefix): hidden on a photo face.
DRAWN_FEATURES = ("eyewhite", "irides", "eye-aperture", "eyelash", "eyebrow", "face-out", "face-line", "blush")


def prompt(change, feature=FEATURE):
    """Klein's edit prompt: the portrait unchanged apart from `change`."""
    return ("The same portrait as the reference image: the same person, face, mask, hair, outfit, framing, size, "
            "position, light, style and background, nothing else changed. "
            f"Change only {change}. No text, no border, one portrait only.")


SAME_LOOK = ("Any light is the same colour as the lights already on the face or mask (no new colours); "
             "the outline, edges and every other part of the mask stay exactly as they are")


def state_prompts(feature):
    feature = feature or FEATURE
    out = {f"light_{k}": prompt(f"{feature}: {v}. {SAME_LOOK}", feature) for k, v in STATES.items()}
    out["eyes_closed"] = prompt(f"the eyes: {EYES_CLOSED}")
    return out


def light_levels(opening, width):
    """The three lights' strengths for a viseme of this opening and width."""
    if opening <= 0.05:
        return {"half": 0.0, "full": 0.0, "round": 0.0}
    if width <= -0.1:
        return {"half": 0.0, "full": 0.0, "round": round(min(1.0, opening / 0.5), 3)}
    if opening >= 0.7:
        full = min(1.0, (opening - 0.4) / 0.6)
        return {"half": round(1 - full, 3), "full": round(full, 3), "round": 0.0}
    return {"half": round(min(1.0, opening / 0.5), 3), "full": 0.0, "round": 0.0}


def changed(neutral, other, region, low=12.0, high=40.0):
    """A soft mask (0..1, portrait pixels) of where `other` differs from `neutral` inside
    `region` (a boolean mask): Klein's edit moves a few pixels everywhere, so only clear changes
    count, softened at the edge."""
    a = np.asarray(neutral, dtype=np.float32)
    b = np.asarray(other, dtype=np.float32)
    diff = mouths.box_blur(np.abs(a - b).mean(2), max(1, a.shape[1] // 300))
    soft = np.clip((diff - low) / (high - low), 0, 1) * region
    im = Image.fromarray((soft * 255).astype(np.uint8))
    im = im.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(max(1, a.shape[1] // 400)))
    return np.asarray(im, dtype=np.float32) / 255


def face_regions(layers, size):
    """Where on the picture to look for the speaking part (from about the eyes down, through
    whatever covers the lower face: See-through often puts a mask in the clothes layer, not the
    face) and for the eyes (upper face), as boolean masks in portrait pixels."""
    face = mouths.layer_alpha(layers / "face.png", size) > 0.2
    ys, xs = np.nonzero(face)
    if not len(xs):
        raise SystemExit("See-through found no face on this picture to rig.")
    y0, y1 = ys.min(), ys.max()
    h = y1 - y0
    pad = h // 4
    lower = np.zeros_like(face)
    lower[int(y0 + 0.45 * h): min(face.shape[0], y1 + int(0.8 * h)), max(0, xs.min() - pad): xs.max() + pad] = True
    upper = np.zeros_like(face)
    upper[int(y0 + 0.15 * h): int(y0 + 0.60 * h)] = True
    return lower, face & upper


def to_canvas(picture, alpha, side, size):
    """An overlay in See-through's square layer canvas (the face part's texture space): the
    portrait was centred in the canvas at the scale that fits its longer side."""
    scale = max(size) / side
    w, h = round(size[0] / scale), round(size[1] / scale)
    ox, oy = round((side - w) / 2), round((side - h) / 2)
    rgba = np.dstack([np.asarray(picture.convert("RGB")), (alpha * 255).astype(np.uint8)])
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(Image.fromarray(rgba, "RGBA").resize((w, h), Image.LANCZOS), (ox, oy))
    return canvas


def components(solid):
    """Connected areas of a small boolean grid (4-neighbour): a label grid, 0 = empty."""
    h, w = solid.shape
    labels = np.zeros((h, w), np.int32)
    n = 0
    for y0, x0 in zip(*np.nonzero(solid)):
        if labels[y0, x0]:
            continue
        n += 1
        labels[y0, x0] = n
        stack = [(y0, x0)]
        while stack:
            y, x = stack.pop()
            for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= yy < h and 0 <= xx < w and solid[yy, xx] and not labels[yy, xx]:
                    labels[yy, xx] = n
                    stack.append((yy, xx))
    return labels, n


def grow(mask, px):
    """A boolean mask grown by about `px` pixels."""
    im = Image.fromarray(mask.astype(np.uint8) * 255)
    for _ in range(max(1, px // 2)):
        im = im.filter(ImageFilter.MaxFilter(5))
    return np.asarray(im) > 0


def main_area(alpha, reach=0.08):
    """Keeps the largest lit area and anything near it; specks elsewhere (Klein touching a brow
    or a cheek) are dropped. `reach` is a fraction of the picture's width. Worked on a grid
    about 200 px wide, then scaled back."""
    h, w = alpha.shape
    step = max(1, w // 200)
    small = alpha[::step, ::step] > 0.25
    labels, n = components(small)
    if n <= 1:
        return alpha
    sizes = np.bincount(labels.ravel())[1:]
    main = labels == 1 + int(np.argmax(sizes))
    near = grow(main, max(1, int(small.shape[1] * reach)))
    keep = np.isin(labels, np.unique(labels[near & (labels > 0)]))
    keep = grow(keep, 2)
    full = np.asarray(Image.fromarray(keep.astype(np.uint8) * 255).resize((w, h), Image.NEAREST)) > 0
    return alpha * grow(full, 4)


def hue_of(picture, alpha):
    """The mean hue (0..1) of the bright, coloured pixels under the overlay; None if grey."""
    hsv = np.asarray(picture.convert("HSV"), dtype=np.float32) / 255
    lit = (alpha > 0.5) & (hsv[..., 1] > 0.35) & (hsv[..., 2] > 0.5)
    if lit.sum() < 20:
        return None
    angle = hsv[..., 0][lit] * 2 * np.pi
    return (np.arctan2(np.sin(angle).mean(), np.cos(angle).mean()) / (2 * np.pi)) % 1


def set_hue(picture, alpha, hue):
    """The overlay's coloured pixels turned to `hue` (saturation and brightness kept), so every
    lit state glows the same colour."""
    hsv = np.asarray(picture.convert("HSV")).copy()
    coloured = (alpha > 0.05) & (hsv[..., 1] > 40)
    hsv[..., 0][coloured] = int(round(hue * 255)) % 256
    return Image.fromarray(hsv, "HSV").convert("RGB")


def glow_hue(neutral, lower):
    """The colour of the lights already on the lower face (a mask's LEDs): the hue of its
    brightest saturated pixels; None if it has none."""
    hsv = np.asarray(neutral.convert("HSV"), dtype=np.float32) / 255
    coloured = lower & (hsv[..., 1] > 0.35)
    if coloured.sum() < 20:
        return None
    # only the brightest coloured pixels: the lights themselves, not hair or cloth they tint
    glow = coloured & (hsv[..., 2] >= np.percentile(hsv[..., 2][coloured], 97))
    if glow.sum() < 20:
        return None
    # the most common hue (a red cloth among cyan lights must not average them to green)
    hues = hsv[..., 0][glow]
    counts, edges = np.histogram(hues, bins=36, range=(0, 1))
    i = int(np.argmax(counts))
    near = hues[(hues >= edges[max(0, i - 1)]) & (hues <= edges[min(36, i + 2)])]
    return float(np.median(near))


def cut(pictures, layers, size, side, outdir):
    """The overlays, on See-through's canvas: each lit state where it differs from the neutral
    portrait (lower face), and the closed eyes (upper face). Returns {name: canvas path}; a state
    that changed nothing is left out."""
    lower, upper = face_regions(layers, size)
    out = {}
    # one colour for every lit state: the face's own lights, else the first state Klein lit
    hue = glow_hue(pictures["closed"], lower)
    for name, picture in pictures.items():
        if name == "closed":
            continue
        region = upper if name == "eyes_closed" else lower
        alpha = main_area(changed(pictures["closed"], picture, region))
        if alpha.max() < 0.5 or (alpha > 0.5).sum() < 40:
            continue
        if name.startswith("light_"):
            hue = hue if hue is not None else hue_of(picture, alpha)
            if hue is not None:
                picture = set_hue(picture, alpha, hue)
        path = outdir / f"overlay-{name.replace('_', '-')}.png"
        to_canvas(picture, alpha, side, size).save(path)
        out[name] = path
    return out


def restore(layers, size, side, outdir):
    """What See-through repainted on the face and the speaking part (a mask's LEDs painted over
    black): the source picture where its reconstruction differs from it, on the canvas, to lie
    over the rig always. None when nothing there was lost."""
    src, rec = layers / "src_img.png", layers / "reconstruction.png"
    if not (src.exists() and rec.exists()):
        return None
    a = np.asarray(Image.open(src).convert("RGBA"), dtype=np.float32)
    r = np.asarray(Image.open(rec).convert("RGBA"), dtype=np.float32)
    if a.shape != r.shape:
        return None
    face = mouths.layer_alpha(layers / "face.png", (side, side)) > 0.2
    ys, xs = np.nonzero(face)
    if not len(xs):
        return None
    region = np.zeros(face.shape, bool)
    h = ys.max() - ys.min()
    eyes = ys.min() + int(0.45 * h)     # from about the eyes down: where a mask or visor sits
    region[eyes: min(side, ys.max() + int(0.8 * h)), max(0, xs.min() - h // 4): xs.max() + h // 4] = True
    diff = mouths.box_blur(np.abs(a[..., :3] - r[..., :3]).mean(2), 2)
    inside = mouths.box_blur((r[..., 3] > 128).astype(np.float32), 3) > 0.99   # the character, not the background
    alpha = np.clip((diff - 25) / 30, 0, 1) * region * inside
    alpha = main_area(alpha, reach=0.04)
    if (alpha > 0.5).sum() < 200:
        return None
    im = Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(2))
    rgba = np.dstack([a[..., :3].astype(np.uint8), np.asarray(im)])
    path = outdir / "overlay-restored.png"
    Image.fromarray(rgba, "RGBA").save(path)
    return path


def mesh_box(rig, node, talk, side):
    """Where a part's texture lies on See-through's square canvas: (left, top, right, bottom) in
    canvas pixels, and the texture's size. A part's uvs (0..1) span its mesh, whose vertices are
    canvas pixels from the centre with y up (catchlight-talk mesh; Catchlight 0.5.0)."""
    proc = subprocess.run([str(talk), "mesh", str(rig), node], capture_output=True, text=True, check=True)
    m = json.loads(proc.stdout)
    v = np.array(m["verts"], dtype=np.float64).reshape(-1, 2)
    uv = np.array(m["uvs"], dtype=np.float64).reshape(-1, 2)
    cx, cy = v[:, 0] + side / 2, side / 2 - v[:, 1]
    a, b = np.polyfit(cx, uv[:, 0], 1)     # u = a * x + b
    c, d = np.polyfit(cy, uv[:, 1], 1)     # v = c * y + d
    xs = sorted(((0 - b) / a, (1 - b) / a))
    ys = sorted(((0 - d) / c, (1 - d) / c))
    return (xs[0], ys[0], xs[1], ys[1]), tuple(m["texture_size"] or (side, side))


def to_texture(canvas, box, size):
    """A full-canvas RGBA picture cut to a part's texture box and sized like its texture."""
    return canvas.transform(tuple(size), Image.EXTENT, box, Image.BICUBIC)


def nodes(rig, talk):
    proc = subprocess.run([str(talk), "parts", str(rig)], capture_output=True, text=True, check=True)
    return json.loads(proc.stdout)["nodes"]


def photo_face(rig, layers, cli, talk):
    """The face part draws the picture's own head (See-through's head layer) and the drawn eye
    and brow parts are hidden: the face looks as drawn or photographed, marks and mask included."""
    parts = nodes(rig, talk)
    face = next((n for n in parts if n["kind"] == "part" and n["name"] == "face"), None)
    if not face or not face["texture"]:
        raise SystemExit("Catchlight's rig has no face part to give the picture's own face.")
    head = Image.open(layers / "head.png").convert("RGBA")
    box, size = mesh_box(rig, face["id"], talk, head.width)
    texture = Path(tempfile.mkdtemp(prefix="forge-face-")) / "face.png"
    to_texture(head, box, size).save(texture)
    subprocess.run([str(cli), "replace-texture", str(rig), face["texture"], str(texture),
                    "--alpha", "straight"], capture_output=True, text=True, check=True)
    hidden = [n["id"] for n in parts if n["kind"] == "part" and n["name"].startswith(DRAWN_FEATURES)]
    for node in hidden:
        subprocess.run([str(cli), "patch", str(rig), node, "opacity", "0", "--node"],
                       capture_output=True, text=True, check=True)
    return face["id"], len(hidden)


def part_cover(rig, node, talk, box, side):
    """Where a part draws on the canvas (its texture's alpha laid on its box), 0..1."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "t.png"
        subprocess.run([str(talk), "texture", str(rig), node_texture(rig, node, talk), str(path)],
                       capture_output=True, text=True, check=True)
        alpha = Image.open(path).convert("RGBA").getchannel("A")
    l, t, r, b = box
    canvas = Image.new("L", (side, side), 0)
    w, h = max(1, round(r - l)), max(1, round(b - t))
    canvas.paste(alpha.resize((w, h), Image.BILINEAR), (round(l), round(t)))
    return np.asarray(canvas, dtype=np.float32) / 255


def node_texture(rig, node, talk):
    return next(n["texture"] for n in nodes(rig, talk) if n["id"] == node)


def best_base(canvas, candidates):
    """The part to lay a canvas overlay on, of `candidates` ({node id: (box, size, z, cover)}):
    the one seen on top (drawn last, z order) under most of the overlay. A mask drawn into the
    face goes on the face, one See-through put into the scarf on the scarf, never on a part
    hidden behind them."""
    alpha = np.asarray(canvas.getchannel("A"), dtype=np.float32) / 255
    ids = list(candidates)
    z = np.array([candidates[n][2] for n in ids], dtype=np.float32)
    covers = np.stack([candidates[n][3] > 0.5 for n in ids])
    top = np.where(covers, z[:, None, None], -np.inf).argmax(0)       # the part on top at each pixel
    seen = covers.any(0)
    weight = [float((alpha * seen * (top == i)).sum()) for i in range(len(ids))]
    return ids[int(np.argmax(weight))]


def speak_with_lights(rig, base, overlays, cli, talk, work, restored=None):
    """The overlays (full canvas) over the parts they lie on (catchlight-talk light): the closed
    eyes on the face, following the rig's eye_left_open; the lights on whichever part holds them
    (the face, or the scarf a mask was drawn into); the restored picture always shown. Then the 21
    standard visemes set the lights. Returns the viseme names set."""
    parts = [n for n in nodes(rig, talk) if n["kind"] == "part" and n["texture"]
             and not n["name"].startswith(DRAWN_FEATURES) and "shadow" not in n["name"]
             and not n["name"].startswith(("face-line", "face-out", "blush", "back hair", "tail"))]
    side = Image.open(next(iter(overlays.values())) if overlays else restored).width
    boxes = {}
    for n in parts:
        try:
            box, size = mesh_box(rig, n["id"], talk, side)
        except (subprocess.CalledProcessError, ValueError, TypeError):
            continue
        boxes[n["id"]] = (box, size, n["z"] or 0, part_cover(rig, n["id"], talk, box, side))
    lights = []
    todo = list(overlays.items()) + ([("restored", restored)] if restored else [])
    for name, path in todo:
        canvas = Image.open(path).convert("RGBA")
        node = base if name == "eyes_closed" else best_base(canvas, boxes)
        box, size = boxes[node][:2] if node in boxes else mesh_box(rig, node, talk, side)
        texture = work / f"tex-{name}.png"
        to_texture(canvas, box, size).save(texture)
        entry = {"base": node, "image": str(texture)}
        if name == "eyes_closed":
            entry.update(param="eye_left_open", name="Eyes closed (picture)", keys=[[0, 1], [1, 0]])
        elif name != "restored":
            level = name.removeprefix("light_")
            entry.update(param=f"speech_light_{level}", name=f"Speech light {level}")
        lights.append(entry)
    lights.sort(key=lambda e: "param" in e)   # the restored picture first, the lights over it
    spec = work / "lights.json"
    spec.write_text(json.dumps({"lights": lights}))
    proc = subprocess.run([str(talk), "light", str(rig), str(spec), str(rig)], capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit("Could not add the speaking lights to the rig: " + proc.stderr.strip()[-300:])
    have = {name.removeprefix("light_") for name in overlays if name.startswith("light_")}
    if not have:
        return []
    # a state Klein drew no change for is stood in for by one that exists
    stand_in = next(k for k in ("half", "full", "round") if k in have)
    for viseme, (opening, width) in STANDARD.items():
        levels = {k: 0.0 for k in have}
        for k, v in light_levels(opening, width).items():
            target = k if k in have else stand_in
            levels[target] = round(min(1.0, levels[target] + v), 3)
        args = [a for k in sorted(have) for a in ("--param", f"speech_light_{k}={levels[k]}")]
        subprocess.run([str(cli), "viseme", "set", str(rig), viseme, *args], capture_output=True, text=True, check=True)
    return list(STANDARD)
