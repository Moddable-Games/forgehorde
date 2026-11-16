"""The baseline: a front-facing character animated from its own pixels, no model.

Works on the finished pixel sprite, so every move is a whole art pixel and no
new colours appear except the hurt flash. Each action is 8 frames on one stage
(the sprite with room above for the hop and to the side for sway and knockback),
the feet always on the same baseline. Ported from Neon Knights' puppet walks and
breathing loops (rpgjs tools/art/puppet-walk.py, idle-breathe.py), which do the
same at sheet scale.

  idle  the body above the hip rises a pixel or two and settles; the waist row
        stretches to fill the gap, legs and feet never move
  walk  front view: the legs split at the gap between the feet, each foot lifts
        in turn, the body bobs and sways over the planted foot
  hop   crouch (squash), take off (stretch), apex, land (squash), settle
  hurt  white flash, knocked back a few pixels with a red tint, recovers

Limits (the same as the puppet walks): long robes and anything touching the
ground between the feet split badly in the walk; side and back views need their
own pictures.
"""
import math

import numpy as np

FRAMES = 8


def stage(sprite, top, side):
    """The sprite on a larger transparent canvas: `top` px free above, `side` px each side, feet on the bottom row."""
    h, w = sprite.shape[:2]
    out = np.zeros((h + top, w + 2 * side, 4), np.uint8)
    out[top:, side:side + w] = sprite
    return out


def shift(img, dy=0, dx=0):
    out = np.zeros_like(img)
    h, w = img.shape[:2]
    ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
    xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
    out[yd, xd] = img[ys, xs]
    return out


def over(dst, src):
    solid = src[..., 3] > 0
    dst[solid] = src[solid]
    return dst


def figure(img):
    """Top row, foot row, left and right columns of the solid pixels."""
    ys, xs = np.nonzero(img[..., 3])
    return ys.min(), ys.max(), xs.min(), xs.max()


def idle(img, hip_f=0.58):
    top, foot, _, _ = figure(img)
    hip = int(top + hip_f * (foot - top))
    amp = max(1, round((foot - top) / 70))
    frames = []
    for k in range(FRAMES):
        rise = round(amp * (0.5 - 0.5 * math.cos(2 * math.pi * k / FRAMES)))
        f = img.copy()
        if rise:
            f[:hip] = shift(img[:hip], -rise)
            f[hip - rise:hip] = img[hip - 1]   # the waist stretches to meet the legs
        frames.append(f)
    return frames


def walk(img, hip_f=0.6, lift_f=0.05, sway_f=0.015):
    top, foot, x0, x1 = figure(img)
    cut = int(top + hip_f * (foot - top))
    upper, legs = img.copy(), img.copy()
    upper[cut:] = 0
    legs[:cut] = 0
    # Split the legs at the emptiest column between the feet.
    low = legs[foot - (foot - cut) // 2:foot + 1, :, 3] > 0
    cols = np.flatnonzero(low.any(0))
    lo, hi = int(cols[0] + 0.3 * (cols[-1] - cols[0])), int(cols[0] + 0.7 * (cols[-1] - cols[0]))
    split = lo + int(np.argmin(low[:, lo:hi + 1].sum(0)))
    left, right = legs.copy(), legs.copy()
    left[:, split:] = 0
    right[:, :split] = 0
    height = foot - top
    lift = max(1, round(lift_f * height))
    frames = []
    for k in range(FRAMES):
        s = math.sin(2 * math.pi * k / FRAMES)
        f = np.zeros_like(img)
        over(f, shift(left, -round(lift * max(0.0, s))))
        over(f, shift(right, -round(lift * max(0.0, -s))))
        bob = round(0.012 * height * abs(s))
        over(f, shift(upper, bob, -round(sway_f * (x1 - x0) * s)))
        frames.append(f)
    return frames


def squash(img, f):
    """Height times f, feet fixed (nearest rows, so pixels stay pixels)."""
    top, foot, _, _ = figure(img)
    h = foot - top + 1
    nh = max(1, round(h * f))
    out = np.zeros_like(img)
    src = top + np.minimum((np.arange(nh) * h / nh).astype(int), h - 1)
    start = foot + 1 - nh
    if start < 0:
        src, start = src[-start:], 0
    out[start:foot + 1] = img[src]
    return out


def hop(img, height_f=0.15):
    top, foot, _, _ = figure(img)
    jump = max(2, round(height_f * (foot - top)))
    steps = [(0, 1.0), (0, 0.92), (0.45, 1.06), (0.85, 1.0), (1.0, 1.0), (0.85, 1.0), (0.45, 1.04), (0, 0.92)]
    return [shift(squash(img, f), -round(up * jump)) for up, f in steps]


def tint(img, colour, amount):
    out = img.copy()
    solid = out[..., 3] > 0
    out[solid, :3] = np.round(out[solid, :3] * (1 - amount) + np.array(colour) * amount).astype(np.uint8)
    return out


def hurt(img):
    _, _, x0, x1 = figure(img)
    kb = max(1, round((x1 - x0) / 40))
    steps = [(0, None), (2, "flash"), (3, "flash"), (3, "red"), (2, "red"), (1, None), (1, None), (0, None)]
    frames = []
    for dx, look in steps:
        f = shift(img, 0, dx * kb)
        if look == "flash":
            f = tint(f, (255, 255, 255), 0.85)
        elif look == "red":
            f = tint(f, (230, 40, 40), 0.35)
        frames.append(f)
    return frames


ACTIONS = {"idle": (idle, 6), "walk": (walk, 8), "hop": (hop, 10), "hurt": (hurt, 12)}   # name: (make, fps)


def baseline(sprite, actions):
    """Every asked action on one stage size; room above for the hop, at the sides for sway and knockback."""
    h, w = sprite.shape[:2]
    st = stage(sprite, top=round(0.18 * h) + 2, side=max(2, round(0.08 * w)))
    return {name: ACTIONS[name][0](st) for name in actions}
