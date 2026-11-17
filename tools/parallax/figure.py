"""A moving figure for a parallax scene: a clip of the character standing still on a plain
screen (green from Video models), keyed into a seamless loop and stood on the foreground.

key():   alpha from how far the screen's own colour beats the others (the screen colour is
         read from the frame's border), the screen's share taken out of edge pixels, then a
         green cap that falls toward crimson on warm pixels: green bounce light on a red cape
         lining read amber-olive (2026-11-17). Pure yellows are lost, so a yellow costume
         wants a blue screen.
loop():  forwards then back (the ends not doubled), so the clip never jumps.
stand(): one scale and anchor for every frame (the lowest solid row on the clicked foot
         point), colours pulled half way toward the scene round the feet and a little
         darker, a contact shadow baked into the ground, and a faded mirror image below the
         feet for a wet floor. Returns full-frame RGBA frames, so the figure is a layer
         like any other and moves with the ground it stands on.
"""
import cv2
import numpy as np


def read(path):
    """Every frame of a clip as float RGB, and its frame rate."""
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 16
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(cv2.cvtColor(f, cv2.COLOR_BGR2RGB).astype(np.float32))
    if not frames:
        raise SystemExit("could not read any frames from the figure clip")
    return frames, (fps if 1 <= fps <= 60 else 16)


def key(frames):
    """Float RGB frames on a plain screen -> RGBA uint8 frames."""
    f0 = frames[0]
    border = np.concatenate([f0[:8].reshape(-1, 3), f0[-8:].reshape(-1, 3), f0[:, :8].reshape(-1, 3), f0[:, -8:].reshape(-1, 3)])
    screen = np.median(border, 0)
    ch = int(np.argmax(screen))                    # the screen's own channel (1 = green)
    others = [c for c in range(3) if c != ch]
    out = []
    for rgb in frames:
        over = rgb[..., ch] - np.maximum(rgb[..., others[0]], rgb[..., others[1]])
        a = cv2.GaussianBlur(1 - np.clip((over - 18) / 50.0, 0, 1), (0, 0), 0.6)
        am = np.maximum(a, 0.15)[..., None]
        c = np.clip((rgb - (1 - am) * screen) / am, 0, 255)
        if ch == 1:
            r, b = c[..., 0], c[..., 2]
            warm = np.clip((r - b) / 80.0, 0, 1)
            cap = (1 - warm) * ((r + b) / 2 + 4) + warm * (b + 0.25 * (r - b))
            c[..., 1] = np.minimum(c[..., 1], cap)
        else:   # any other screen: its channel no higher than the average of the other two
            c[..., ch] = np.minimum(c[..., ch], (c[..., others[0]] + c[..., others[1]]) / 2 + 4)
        out.append(np.dstack([c, a[..., None] * 255]).astype(np.uint8))
    return out


def loop(frames):
    return frames + frames[-2:0:-1]


def stand(frames, ground, foot, height, reflection=0.3, mirror=False):
    """frames: RGBA (the figure); ground: the foreground layer's RGB, which gets the contact
    shadow (changed in place); foot: (x, y) px where the feet stand; height: px.
    Returns full-frame RGBA frames the size of `ground`."""
    if mirror:
        frames = [f[:, ::-1] for f in frames]
    h, w = ground.shape[:2]
    a0 = frames[0][..., 3] > 128
    rows, cols = np.where(a0)
    if not rows.size:
        raise SystemExit("nothing left of the figure after keying out the screen")
    top, low = rows.min(), rows.max()
    mid = float(np.median(cols[rows > low - 20]))   # between the feet
    k = height / max(low - top, 1)
    fh, fw = frames[0].shape[:2]
    sw, sh = max(1, round(fw * k)), max(1, round(fh * k))
    fx, fy = foot
    ox, oy = round(fx - mid * k), round(fy - low * k)

    # grade toward the scene round the feet
    ref = ground[max(0, fy - height):min(h, fy + height // 4), max(0, fx - height):min(w, fx + height)].reshape(-1, 3).astype(np.float32)
    px = frames[0][a0][:, :3].astype(np.float32)
    hm, hs, rm, rs = px.mean(0), px.std(0) + 1, ref.mean(0), ref.std(0) + 1

    # contact shadow
    shadow = np.zeros((h, w), np.float32)
    cv2.ellipse(shadow, (int(fx), int(fy)), (max(1, round(height * 0.22)), max(1, round(height * 0.035))), 0, 0, 360, 1.0, -1)
    shadow = cv2.GaussianBlur(shadow, (0, 0), max(1, height * 0.02)) * 0.55
    ground[...] = (ground * (1 - shadow[..., None])).astype(ground.dtype)

    gap = sh - round(low * k)          # rows under the feet in the scaled frame
    fade = np.clip(1 - (np.arange(sh) - gap) / (height * 0.45), 0, 1) ** 1.5 * reflection
    out = []
    for f in frames:
        s = cv2.resize(f, (sw, sh), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC).astype(np.float32)
        s[..., :3] = (0.5 * s[..., :3] + 0.5 * ((s[..., :3] - hm) / hs * rs + rm)) * 0.85
        s = np.clip(s, 0, 255)
        canvas = np.zeros((h, w, 4), np.float32)
        if reflection > 0:
            r = s[::-1].copy()
            r[..., 3] *= fade[:, None]
            r = cv2.GaussianBlur(r, (0, 0), 1.5)
            _over(canvas, r, ox, fy - gap)
        _over(canvas, s, ox, oy)
        out.append(canvas.round().astype(np.uint8))
    return out


def _over(canvas, im, x, y):
    """Alpha-composite float RGBA `im` onto float RGBA `canvas` at (x, y), clipped."""
    h, w = canvas.shape[:2]
    ih, iw = im.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(w, x + iw), min(h, y + ih)
    if x0 >= x1 or y0 >= y1:
        return
    src = im[y0 - y:y1 - y, x0 - x:x1 - x]
    dst = canvas[y0:y1, x0:x1]
    sa, da = src[..., 3:4] / 255, dst[..., 3:4] / 255
    oa = sa + da * (1 - sa)
    rgb = (src[..., :3] * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(oa, 1e-6)
    canvas[y0:y1, x0:x1] = np.concatenate([rgb, oa * 255], -1)
