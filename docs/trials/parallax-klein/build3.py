"""Three-layer scene (scene 7 method) from: original, plate (figure removed), below (city
continued under the rooftop), figure mask + box. Writes layer images and masks, and a spec.
usage: build3.py <out dir> <original> <plate> <below> <mask.png> x0,y0,x1,y1"""
import sys
from pathlib import Path

sys.path.insert(0, "/Applications/MAMP/htdocs/personal/forge/tools/depth-map")
sys.path.insert(0, "/Applications/MAMP/htdocs/personal/forge/tools/parallax")
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage

import depth
import scene

out, orig_p, plate_p, below_p, mask_p, box = sys.argv[1:7]
out = Path(out); out.mkdir(parents=True, exist_ok=True)
orig = np.array(Image.open(orig_p).convert("RGB"))
plate = np.array(Image.open(plate_p).convert("RGB")).astype(np.float32)
below = np.array(Image.open(below_p).convert("RGB"))
H, W = plate.shape[:2]
rows = np.arange(H)[:, None].astype(np.float32)

# magenta corners Klein leaves in an extended picture: painted out
mag = (below[..., 0] > 180) & (below[..., 2] > 150) & (below[..., 1] < 90)
mag = ndimage.binary_dilation(mag, iterations=4)
if mag.any():
    below = cv2.inpaint(below, mag.astype(np.uint8), 7, cv2.INPAINT_TELEA)
below = below.astype(np.float32)

raw = depth.estimate(Image.fromarray(plate.astype(np.uint8)).convert("RGBA"), "large")[0].astype(np.float32)
roof = depth.three(depth.sharpen(raw), np.full((H, W), 255, np.uint8))[0][0]

# foreground: rooftop + figure (BiRefNet mask at its box)
x0, y0, x1, y1 = map(int, box.split(","))
hero = np.zeros((H, W), np.float32)
hero[y0:y1, x0:x1] = np.array(Image.open(mask_p).convert("L"), np.float32) / 255
np.save(out / "m-fg.npy", np.maximum(roof.astype(np.float32), hero))
Image.fromarray(orig).save(out / "L-fg.png")

# city: the plate, the below picture under the roof (matched over 110 rows, blended over 60)
edge = ndimage.median_filter(np.where(roof.any(0), roof.argmax(0), H).astype(np.float32), size=41)[None, :]
band = (rows < edge) & (rows >= edge - 110)
bm = below.copy()
for k in range(3):
    s, t = below[..., k][band], plate[..., k][band]
    bm[..., k] = (below[..., k] - s.mean()) / max(s.std(), 1) * t.std() + t.mean()
t = np.clip((rows - (edge - 60)) / 60.0, 0, 1)
t = (t * t * (3 - 2 * t))[..., None]
Image.fromarray((plate * (1 - t) + np.clip(bm, 0, 255) * t).astype(np.uint8)).save(out / "L-city.png")

# skyline: a wide envelope over the depth skyline, raised 20 px; soft 28 px top; moon kept out
top = float(np.median(raw[: H // 20]))
hit = ndimage.binary_opening(raw > top + 0.004, np.ones((7, 3), bool))
first = np.where(hit.any(0), hit.argmax(0), H).astype(np.float32)
line = (ndimage.gaussian_filter1d(ndimage.minimum_filter1d(first, 121), 25) - 20)[None, :]
p = plate.astype(int)
red = (p[..., 0] > 150) & (p[..., 0] > p[..., 1] + 70)
lab, n = ndimage.label(red)
moon = np.zeros((H, W), bool)
if n:
    sizes = ndimage.sum(red, lab, range(1, n + 1))
    cy = ndimage.center_of_mass(red, lab, range(1, n + 1))
    up = [i + 1 for i in range(n) if cy[i][0] < H * 0.35 and sizes[i] > 2000]
    if up:
        moon = ndimage.binary_fill_holes(ndimage.binary_dilation(lab == max(up, key=lambda k: sizes[k - 1]), iterations=5))
a = np.clip((rows - (line - 28)) / 28.0, 0, 1)
a = a * a * (3 - 2 * a)
a[moon] = 0
np.save(out / "m-city.npy", cv2.GaussianBlur(a.astype(np.float32), (0, 0), 1.5))

# sky: the plate above the city's soft edge (and the moon), haze grown from it below
known = (rows < line - 28) | moon
Image.fromarray(scene._haze(plate.astype(np.uint8), known, ~known)).save(out / "L-sky.png")
print("moon px", int(moon.sum()), "line rows", int(line.min()), int(line.max()), "magenta painted", int(mag.sum()))
