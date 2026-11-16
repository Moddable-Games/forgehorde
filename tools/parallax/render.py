"""Camera moves over a depth scene, rendered frame by frame to H.264.

Two methods, so they can be compared on the same picture:
- layers: the filled layers (scene.py) slide and scale by their nearness,
  far to near, composited with their alpha;
- warp: every pixel moves by its own depth (a backward map through
  cv2.remap, refined twice): smooth depth, but edges stretch where a near
  thing uncovers what is behind it.

Every move loops (the last frame leads back into the first). The
the farthest layer barely moves (FAR_MOVE) and every nearer one moves the same way,
more the nearer it is; the frame is cropped by the largest move
and scaled back so no edge shows.
"""
import math

import cv2
import imageio_ffmpeg
import numpy as np

FAR_MOVE = 0.04   # how far the farthest layer moves, as a share of the nearest layer's move
ZOOM = 0.06    # push: how much the nearest layer grows at the peak


def motion(name, p):
    """(x, y, zoom) for phase p in [0, 1); x and y in [-1, 1], zoom in [0, 1]."""
    s, c = math.sin(2 * math.pi * p), math.cos(2 * math.pi * p)
    if name == "orbit":
        return c, 0.5 * s, 0.0
    if name == "circle":
        return c, s, 0.0
    if name == "push":
        return 0.0, 0.0, (1 - c) / 2
    if name == "rise":
        return 0.0, s, 0.0
    return s, 0.0, 0.0   # drift


def crop_for(name, reach, w, h):
    """Pixels to crop from the left and right (the top and bottom lose the same share of the
    height) so no edge of the frame shows. A vertical move needs a vertical crop of its own:
    sized for side moves only, rise and orbit showed the bottom edge (2026-11-16)."""
    ax, ay = {"drift": (1, 0), "orbit": (1, 0.5), "circle": (1, 1), "rise": (0, 1), "push": (0, 0)}.get(name, (1, 1))
    side = max(ax, ay * w / h) * reach * 1.05
    grow = (ZOOM + 0.01) * max(w, h) / 2 if name == "push" else 0
    return math.ceil(side + grow) + 2


def factor(nearness, near, far):
    """How much a depth moves, from FAR_MOVE (farthest) to 1 (nearest), all the same way.
    Until 2026-11-16 a pivot a quarter of the way from far stood still and the sky moved a
    third of the foreground's move the other way: Mark found the background far too busy,
    and the city, near the pivot, hardly moved."""
    span = max(near - far, 1e-6)
    return FAR_MOVE + (1 - FAR_MOVE) * (nearness - far) / span


def _affine(w, h, dx, dy, scale):
    m = cv2.getRotationMatrix2D((w / 2, h / 2), 0, scale)
    m[:, 2] += (dx, dy)
    return m


def frame_layers(layers, move, reach, w, h, weather=None, i=0):
    """weather: a weather.make() effect drawn over the composite; fog (weather.behind) goes
    in just before the nearest layer, so a figure stands in front of it. i = frame number."""
    x, y, z = move
    near, far = layers[0]["nearness"], layers[-1]["nearness"]
    out = np.zeros((h, w, 3), np.float32)
    behind = weather is not None and getattr(weather, "behind", False)
    for k, layer in enumerate(reversed(layers)):   # far first
        if behind and k == len(layers) - 1:
            out = weather.draw(out, i, x * reach, y * reach)
        f = factor(layer["nearness"], near, far)
        m = _affine(w, h, x * reach * f, y * reach * f, 1 + ZOOM * z * max(f, 0) + 0.01 * z)
        border = cv2.BORDER_REPLICATE if k == 0 else cv2.BORDER_CONSTANT
        moved = cv2.warpAffine(layer["rgba"], m, (w, h), flags=cv2.INTER_LINEAR, borderMode=border).astype(np.float32)
        a = moved[..., 3:4] / 255
        out = moved[..., :3] * a + out * (1 - a)
    if weather is not None and not behind:
        out = weather.draw(out, i, x * reach, y * reach)
    return out


def frame_warp(rgb, f, move, reach, w, h):
    """Backward map: the source of each output pixel, by the depth found there."""
    x, y, z = move
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    cx, cy = w / 2, h / 2
    sx, sy = gx, gy
    for _ in range(3):
        here = cv2.remap(f, sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        scale = 1 + ZOOM * z * np.maximum(here, 0) + 0.01 * z
        sx = cx + (gx - x * reach * here - cx) / scale
        sy = cy + (gy - y * reach * here - cy) / scale
    return cv2.remap(rgb, sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)


def write(path, frames_fn, count, w, h, fps, crop):
    """Encode count frames (frames_fn(i) -> float RGB) after cropping `crop` px from the
    left and right and the same share of the height from top and bottom (one zoom for
    both axes: an equal crop on a wide frame stretched it 5 % tall, 2026-11-16)."""
    cy = round(crop * h / w)
    ow, oh = (w // 2) * 2, (h // 2) * 2
    writer = imageio_ffmpeg.write_frames(str(path), (ow, oh), fps=fps, codec="libx264", pix_fmt_out="yuv420p",
                                         output_params=["-crf", "18", "-movflags", "+faststart"], macro_block_size=2)
    writer.send(None)
    for i in range(count):
        im = frames_fn(i)[cy:h - cy, crop:w - crop]
        im = cv2.resize(im, (ow, oh), interpolation=cv2.INTER_CUBIC)
        writer.send(np.clip(im, 0, 255).astype(np.uint8).tobytes())
    writer.close()
