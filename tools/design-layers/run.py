"""Picture to layers: one flat picture in, the parts a design is made of out, ready for the
Design editor. Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

  1. Text: Apple's Vision framework reads every line (ocr.py); within each line the letters
     are told from what is behind them, and any glow round them is followed out, so both
     can be lifted off the picture. Lines that belong together become one paragraph.
  2. The main subject: BiRefNet cuts it out as its own picture layer (optional).
  3. The background: what the text and subject covered is painted in (OpenCV's Telea, or
     FLUX.2 Klein for big areas, through the parallax tool's Klein runner).

Writes background.png, subject.png, text-mask.png (the letters only, for the server's font
matching), check.png and layers.json. The server turns layers.json into a design (POST
/api/designs/from-job/<job>), choosing a font for each paragraph by drawing candidates
with Skia and comparing them with text-mask.png.
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ocr  # noqa: E402


def say(line):
    print(line, file=sys.stderr, flush=True)


# ---- text: letters, glow, colour ------------------------------------------------------------

def lab(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)


def letters(rgb, box):
    """The letters of one line: (core mask, removal mask, colour, glow or None), all at the
    picture's size, or None when the line cannot be told from its background."""
    H, W = rgb.shape[:2]
    x, y, w, h = box
    pad = int(round(h * 0.7))
    X0, Y0, X1, Y1 = max(0, int(x) - pad), max(0, int(y) - pad), min(W, int(x + w) + pad), min(H, int(y + h) + pad)
    crop = lab(rgb[Y0:Y1, X0:X1])
    inside = np.zeros(crop.shape[:2], bool)
    bx0, by0 = int(x) - X0, int(y) - Y0
    grow_y = int(round(h * 0.12))   # Vision's boxes can clip the tops of capitals and accents
    inside[max(0, by0 - grow_y):by0 + int(h) + grow_y + 1, max(0, bx0):bx0 + int(w) + 1] = True
    ring = ~cv2.dilate(inside.astype(np.uint8), np.ones((3, 3)), iterations=max(2, pad // 2)).astype(bool)
    if ring.sum() < 20:
        ring = ~inside
    bg = np.median(crop[ring], axis=0)

    # three colour groups inside the box (background, any glow or shadow, letters): the one
    # furthest from the background is the letters
    px = crop[inside].reshape(-1, 3)
    if len(px) < 30:
        return None
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    _, labels, centres = cv2.kmeans(px, 3, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    order = np.argsort(np.linalg.norm(centres - bg, axis=1))
    far, middle = int(order[2]), centres[order[1]]
    span = centres[far] - bg
    t = float((middle - bg) @ span / (span @ span))
    off = float(np.linalg.norm((middle - bg) - t * span))
    if off < 15:   # no glow: the middle group is only soft edges, so two groups say it better
        _, labels, centres = cv2.kmeans(px, 2, None, crit, 3, cv2.KMEANS_PP_CENTERS)
        far = int(np.argmax(np.linalg.norm(centres - bg, axis=1)))
    ink = centres[far]
    if np.linalg.norm(ink - bg) < 18:
        return None
    core = np.zeros(crop.shape[:2], np.uint8)
    core[inside] = (labels.ravel() == far).astype(np.uint8)
    # the letters' soft edges: next to them, and coloured part way from the background to
    # the letters (a glow is a different colour, so it stays out)
    span = ink - bg
    t = ((crop - bg) @ span) / float(span @ span)
    off = np.linalg.norm((crop - bg) - t[..., None] * span, axis=2)
    edge = (t > 0.4) & (off < 12) & inside   # coverage the font drawings are compared at
    core |= (cv2.dilate(core, np.ones((3, 3), np.uint8)) & edge.astype(np.uint8))
    core = cv2.morphologyEx(core, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    if core.sum() < 15:
        return None
    solid = cv2.erode(core, np.ones((3, 3), np.uint8))
    colour_px = rgb[Y0:Y1, X0:X1][(solid if solid.sum() > 10 else core).astype(bool)]
    colour = np.median(colour_px, axis=0)

    # follow a glow or shadow out from the letters: pixels shifted from the background
    # towards the colour just off the letters, and not in some other direction (so the
    # busy detail of a photo behind the text is never taken for glow)
    dist = cv2.distanceTransform((1 - core).astype(np.uint8), cv2.DIST_L2, 3)
    reach = max(3.0, h * 0.75)
    near = (dist > 2.5) & (dist < max(5.0, h * 0.15))
    shift = np.median(crop[near], axis=0) - bg if near.any() else np.zeros(3)
    grown = core.copy()
    if np.linalg.norm(shift) > 5:
        unit = shift / np.linalg.norm(shift)
        v = crop - bg
        along = v @ unit
        across = np.linalg.norm(v - along[..., None] * unit, axis=2)
        glowish = ((along > 3) & (across < np.maximum(6, along * 0.6)) & (dist <= reach)).astype(np.uint8)
        for _ in range(int(reach)):
            nxt = (cv2.dilate(grown, np.ones((3, 3), np.uint8)) & glowish) | grown
            if (nxt == grown).all():
                break
            grown = nxt
    halo = grown & (dist > 2.5).astype(np.uint8)
    # a margin past the letters that grows with their size: generated lettering often has a
    # faint shadow or soft edge too weak to follow, which a fill would copy into the hole
    remove = cv2.dilate(grown, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)), iterations=max(2, int(round(h * 0.12))))

    glow = None
    if halo.sum() > 0.35 * core.sum():
        # the glow's colour where it is strongest (just off the letters), its size from how
        # far it reaches (the editor's glow fades out at about 1.5 times its size)
        near = halo.astype(bool) & (dist > 3.5) & (dist < max(6.0, h * 0.2))
        if near.sum() > 20:
            gap = np.linalg.norm(crop[near] - bg, axis=1)
            strong = rgb[Y0:Y1, X0:X1][near][gap >= np.percentile(gap, 75)]
            seen = np.median(strong, axis=0)
            # what is seen is the glow laid thinly over the background: carry on from the
            # background through it until a channel runs out, to get the glow's own colour
            under = np.median(rgb[Y0:Y1, X0:X1][ring], axis=0)
            d = seen - under
            room = [((255 if v > 0 else 0) - u) / v for u, v in zip(under, d) if abs(v) > 1]
            t = max(1.0, min(room)) if room else 1.0
            g = np.clip(under + d * t, 0, 255)
            glow = {"colour": "#%02x%02x%02x" % tuple(int(v) for v in g),
                    "opacity": round(float(min(1.0, 2.0 / t)), 2),
                    "size": round(float(np.percentile(dist[halo.astype(bool)], 90)) / 1.5, 1)}

    def full(m):
        out = np.zeros((H, W), np.uint8)
        out[Y0:Y1, X0:X1] = m
        return out
    return full(core), full(remove), "#%02x%02x%02x" % tuple(int(v) for v in colour), glow


def colour_gap(a, b):
    ca = np.array([[[int(a[i:i + 2], 16) for i in (1, 3, 5)]]], np.uint8)
    cb = np.array([[[int(b[i:i + 2], 16) for i in (1, 3, 5)]]], np.uint8)
    return float(np.linalg.norm(lab(ca)[0, 0] - lab(cb)[0, 0]))


def paragraphs(found):
    """Lines that belong together (same height, close below each other, lined up on the
    left, centre or right, same colour) as one paragraph each, top to bottom."""
    out = []
    for ln in sorted(found, key=lambda l: l["box"][1]):
        x, y, w, h = ln["box"]
        for p in out:
            last = p["lines"][-1]
            lx, ly, lw, lh = last["box"]
            if not (0.75 < h / lh < 1.33 and 0 <= y - (ly + lh) < 0.9 * lh and colour_gap(ln["colour"], last["colour"]) < 20):
                continue
            tol = 0.6 * lh
            gaps = {"left": abs(x - lx), "centre": abs((x + w / 2) - (lx + lw / 2)), "right": abs((x + w) - (lx + lw))}
            # the edge that lines up best; a paragraph keeps the alignment it started with
            fits = sorted((g, a) for a, g in gaps.items() if g < tol and (not p["align"] or a == p["align"]))
            if fits:
                p["align"] = fits[0][1]
                p["lines"].append(ln)
                break
        else:
            out.append({"lines": [ln], "align": None})
    for p in out:
        p["align"] = p["align"] or "left"
    return out


# ---- the main subject -----------------------------------------------------------------------

def subject_mask(rgb, say):
    """BiRefNet's 0-1 mask of the main subject (as the birefnet-cutout tool runs it)."""
    import torch
    from torchvision import transforms
    from transformers import AutoModelForImageSegmentation
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    say(f"BiRefNet on {device}: finding the main subject")
    model = AutoModelForImageSegmentation.from_pretrained("ZhengPeng7/BiRefNet", trust_remote_code=True).to(device).eval()
    prep = transforms.Compose([transforms.Resize((1024, 1024)), transforms.ToTensor(),
                               transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
    with torch.no_grad():
        dtype = next(model.parameters()).dtype
        pred = model(prep(Image.fromarray(rgb)).unsqueeze(0).to(device, dtype))[-1].sigmoid().float().cpu()[0, 0].numpy()
    del model
    if device == "mps":
        torch.mps.empty_cache()
    return cv2.resize(pred, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_LINEAR)


# ---- painting in what was lifted off ---------------------------------------------------------

def telea(rgb, mask):
    """OpenCV's Telea fill; big pictures are filled at a smaller size and the fill scaled
    back up, only where the mask is."""
    H, W = rgb.shape[:2]
    k = min(1.0, 1400 / max(H, W))
    if k < 1:
        small = cv2.resize(rgb, (int(W * k), int(H * k)), interpolation=cv2.INTER_AREA)
        m = cv2.resize(mask, (int(W * k), int(H * k)), interpolation=cv2.INTER_NEAREST)
        filled = cv2.resize(cv2.inpaint(small, m, 5, cv2.INPAINT_TELEA), (W, H), interpolation=cv2.INTER_CUBIC)
    else:
        filled = cv2.inpaint(rgb, mask, 5, cv2.INPAINT_TELEA)
    # Telea's fill is perfectly smooth: give it the grain of the picture round the hole, or
    # the hole shows as a smooth shape (lifted letters stay readable as ghosts)
    # measured a little away from the hole, where the lifted letters' soft edges are gone
    ring = (cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=24) > 0) & ~(cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=8) > 0)
    if ring.sum() > 100:
        fine = rgb.astype(np.float32) - cv2.GaussianBlur(rgb, (0, 0), 1.5).astype(np.float32)
        grain = float(np.clip(fine[ring].std(), 0, 12))
        if grain > 0.5:
            noise = np.random.default_rng(7).normal(0, grain, rgb.shape).astype(np.float32)
            noise = cv2.GaussianBlur(noise, (0, 0), 0.6) * 1.6
            filled = np.clip(filled.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    out = rgb.copy()
    out[mask > 0] = filled[mask > 0]
    return out


def smooth_fill(rgb, filled, hole):
    """Where a hole sits in smooth colour (a flat or gradient background), replace the fill
    with a gentle colour surface fitted to the picture a little way off (so faint shadows
    and soft edges next to the lifted letters are not copied in), plus matching grain.
    Holes in detailed areas keep the fill they were given."""
    H, W = hole.shape
    out = filled.copy()
    n, labels, stats, _ = cv2.connectedComponentsWithStats(hole)
    everything = cv2.dilate(hole, np.ones((3, 3), np.uint8), iterations=4) > 0
    # one grain for every hole, measured a little way off them all (tiny rings are unreliable)
    around = (cv2.dilate(hole, np.ones((3, 3), np.uint8), iterations=24) > 0) & ~(cv2.dilate(hole, np.ones((3, 3), np.uint8), iterations=8) > 0)
    fine = rgb.astype(np.float32) - cv2.GaussianBlur(rgb, (0, 0), 1.5).astype(np.float32)
    grain = float(np.clip(fine[around].std(), 0, 12)) if around.sum() > 100 else 0.0
    for k in range(1, n):
        x, y, w, h = stats[k, :4]
        part = (labels == k) & (hole > 0)
        if not part.any():
            continue
        r1 = 4 + 0.1 * min(h, 240)
        dist = cv2.distanceTransform((~part).astype(np.uint8), cv2.DIST_L2, 3)
        ring = (dist > r1) & (dist < r1 * 2.2) & ~everything
        if ring.sum() < 200:
            continue
        ys, xs = np.nonzero(ring)
        sx, sy = max(w, 1), max(h, 1)
        def terms(xx, yy):
            u, v = (xx - x) / sx, (yy - y) / sy
            return np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], 1)
        A = terms(xs.astype(np.float32), ys.astype(np.float32))
        target = rgb[ys, xs].astype(np.float32)
        keep = np.ones(len(A), bool)
        for _ in range(3):             # fit, drop what does not fit (a stray shape), fit again
            coef, *_ = np.linalg.lstsq(A[keep], target[keep], rcond=None)
            resid = np.linalg.norm(target - A @ coef, axis=1)
            spread = resid[keep].std()
            keep = resid < max(3 * spread, 2)
        if keep.mean() < 0.7 or resid[keep].std() > 3.5:   # not smooth round here: keep the other fill
            continue
        hy, hx = np.nonzero(part)
        surface = terms(hx.astype(np.float32), hy.astype(np.float32)) @ coef
        surface += np.random.default_rng(k).normal(0, grain, surface.shape)
        out[hy, hx] = np.clip(surface, 0, 255).astype(np.uint8)
    return out


def detail_weight(rgb, hole):
    """0-1 per pixel: how much detail the picture has round each part of a hole (local
    spread of brightness, carried into the hole by Telea)."""
    grey = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    k = (15, 15)
    spread = np.sqrt(np.maximum(cv2.blur(grey * grey, k) - cv2.blur(grey, k) ** 2, 0))
    spread[cv2.dilate(hole, np.ones((3, 3), np.uint8), iterations=3) > 0] = 0
    spread = np.clip(spread, 0, 255).astype(np.uint8)
    carried = telea(np.dstack([spread] * 3), hole)[..., 0].astype(np.float32)
    return np.clip((carried - 6) / 10, 0, 1)


def klein_fill(rgb, mask, prompt, say):
    """Klein draws the picture with the masked parts painted magenta taken away; its
    drawing is used only inside the mask (feathered), matched to the colours round it."""
    sys.path.insert(0, str(HERE.parent / "parallax"))
    import klein
    shown = rgb.copy()
    shown[mask > 0] = (255, 0, 255)
    drawn = klein.edit(shown, prompt or ("Remove the magenta areas completely and continue the background "
                                         "naturally behind them. Change nothing else."), say=say)
    ring = cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=12).astype(bool) & ~mask.astype(bool)
    if ring.sum() > 50:   # match Klein's colours to the picture's round the hole
        drawn = drawn.astype(np.float32)
        for c in range(3):
            a, b = rgb[..., c][ring].astype(np.float32), drawn[..., c][ring]
            drawn[..., c] = (drawn[..., c] - b.mean()) * (a.std() / max(b.std(), 1)) + a.mean()
        drawn = np.clip(drawn, 0, 255).astype(np.uint8)
    soft = cv2.GaussianBlur(cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=3).astype(np.float32), (0, 0), 3)[..., None]
    soft = np.clip(soft * 1.5, 0, 1)
    return (rgb * (1 - soft) + drawn * soft).astype(np.uint8)


# ---- the run -------------------------------------------------------------------------------------

def check_image(rgb, background, subject, paras, outdir):
    """Three panels: the picture with each paragraph boxed, the background left behind, and
    the subject on a checker."""
    H, W = rgb.shape[:2]
    a = rgb.copy()
    for i, p in enumerate(paras):
        xs = [l["box"][0] for l in p["lines"]] + [l["box"][0] + l["box"][2] for l in p["lines"]]
        ys = [l["box"][1] for l in p["lines"]] + [l["box"][1] + l["box"][3] for l in p["lines"]]
        cv2.rectangle(a, (int(min(xs)) - 3, int(min(ys)) - 3), (int(max(xs)) + 3, int(max(ys)) + 3), (0, 229, 255), max(2, W // 500))
    panels = [a, background]
    if subject is not None:
        tile = max(8, W // 60)
        yy, xx = np.mgrid[0:H, 0:W]
        checker = np.where(((yy // tile + xx // tile) % 2)[..., None] == 0, 205, 160).astype(np.uint8).repeat(3, 2)
        al = subject[..., 3:4].astype(np.float32) / 255
        panels.append((subject[..., :3] * al + checker * (1 - al)).astype(np.uint8))
    gap = np.full((H, max(8, W // 80), 3), 40, np.uint8)
    row = np.concatenate(sum(([p, gap] for p in panels), [])[:-1], axis=1)
    img = Image.fromarray(row)
    img.thumbnail((2400, 2400), Image.LANCZOS)
    img.save(outdir / "check.png")


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    started = time.time()
    source = Image.open(i["image"])
    rgb = np.array(source.convert("RGB"))
    H, W = rgb.shape[:2]
    say(f"{W} x {H} picture")
    lift_text = i.get("lettering", "lift") == "lift"
    remove = np.zeros((H, W), np.uint8)
    core_all = np.zeros((H, W), np.uint8)

    paras = []
    if lift_text:
        found = []
        for ln in ocr.lines(i["image"]):
            if ln["confidence"] < 0.3 or not ln["text"].strip():
                continue
            got = letters(rgb, ln["box"])
            if not got:
                say(f"  left in the picture (cannot tell it from behind): {ln['text']!r}")
                continue
            core, rem, colour, glow = got
            ln.update(colour=colour, glow=glow, core=core)
            found.append(ln)
            remove |= rem
            core_all |= core
        paras = paragraphs(found)
        say(f"text: {len(found)} lines in {len(paras)} paragraphs")
        for p in paras:
            say(f"  {p['align']}: " + " / ".join(l["text"] for l in p["lines"]))

    text_hole = remove.copy()
    subject = None
    subject_hole = None
    sub_box = None
    if i.get("subject", "cut") == "cut":
        m = subject_mask(rgb, say)
        hard = (m > 0.5).astype(np.uint8)
        share = hard.mean()
        text_share = (hard & cv2.dilate(remove, np.ones((5, 5), np.uint8))).sum() / max(hard.sum(), 1)
        if share < 0.01 or share > 0.85:
            say(f"no separate subject (it would be {share:.0%} of the picture)")
        elif text_share > 0.4:
            say("the main subject is the lettering itself: kept as text, not cut out")
        else:
            body = telea(rgb, remove) if remove.any() else rgb   # letters over the subject lifted off it too
            alpha = (np.clip(m, 0, 1) * 255).astype(np.uint8)
            subject = np.dstack([body, alpha])
            ys, xs = np.nonzero(alpha > 8)
            sub_box = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
            Image.fromarray(subject[sub_box[1]:sub_box[3], sub_box[0]:sub_box[2]]).save(outdir / "subject.png")
            grow = max(3, round(max(H, W) / 250))
            subject_hole = cv2.dilate(hard, np.ones((3, 3), np.uint8), iterations=grow)
            say(f"subject: {share:.0%} of the picture, box {sub_box}")

    # Telea everywhere first; with Klein, its drawing is blended in only where the picture
    # round the hole has detail (Telea smears detail, and Klein invents things in flat colour)
    hole = text_hole | (subject_hole if subject_hole is not None else 0)
    background = smooth_fill(rgb, telea(rgb, hole), text_hole) if hole.any() else rgb
    if hole.any():
        how = i.get("fill", "telea")
        say(f"painting in {hole.mean():.1%} of the picture ({how})")
        if how == "klein":
            weight = detail_weight(rgb, hole)
            if (weight[hole > 0] > 0.05).any():
                wide = hole.copy()
                if subject_hole is not None:   # room round the subject for Klein to blend
                    wide |= cv2.dilate(subject_hole, np.ones((3, 3), np.uint8), iterations=max(4, round(max(H, W) / 120)))
                drawn = klein_fill(background, wide, (i.get("fill_prompt") or "").strip(), say)
                w = np.where(wide > 0, np.maximum(weight, (subject_hole if subject_hole is not None else 0) * 1.0), 0)[..., None]
                background = (background * (1 - w) + drawn * w).astype(np.uint8)
            else:
                say("  only flat colour round the holes: Telea is enough")
    Image.fromarray(background).save(outdir / "background.png")
    Image.fromarray(core_all * 255).save(outdir / "text-mask.png")
    check_image(rgb, background, subject, paras, outdir)

    layers = {"width": W, "height": H, "background": "background.png",
              "subject": {"file": "subject.png", "box": sub_box} if subject is not None else None,
              "text": [{"align": p["align"], "lines": [{k: l[k] for k in ("text", "box", "words", "colour", "glow", "confidence")}
                                                       for l in p["lines"]]} for p in paras]}
    (outdir / "layers.json").write_text(json.dumps(layers, indent=1))
    files = ["check.png", "background.png"] + (["subject.png"] if subject is not None else []) + ["text-mask.png", "layers.json"]
    print(json.dumps({"files": files, "data": {"lines": sum(len(p["lines"]) for p in paras), "paragraphs": len(paras),
                      "subject": subject is not None, "seconds": round(time.time() - started, 1)}}))


if __name__ == "__main__":
    main()
