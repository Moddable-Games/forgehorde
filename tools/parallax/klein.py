"""FLUX.2 Klein from inside the parallax tool: the image-models tool's own script run as a
child with the same stdin contract, so Klein keeps its engine sandbox and settings. A run
that asks for it is put in the heavy lane (tool.json heavy_when). The child is in this job's
process group, so cancelling the job stops it too."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "image-models" / "run.py"
PYTHON = os.environ.get("FORGE_MFLUX_PYTHON", os.path.expanduser("~/.local/share/forge/mflux-venv/bin/python"))
SHAPES = {"wide": 1344 / 768, "tall": 768 / 1344, "square": 1.0}


def edit(rgb, prompt, model="flux2-klein-4b", seed=7, say=print):
    """Klein's edit of `rgb` (uint8 RGB) by `prompt`, returned at rgb's size."""
    if not Path(PYTHON).exists():
        raise SystemExit(f"the Klein fill needs the image-models runtime ({PYTHON})")
    h, w = rgb.shape[:2]
    shape = min(SHAPES, key=lambda s: abs(np.log(SHAPES[s] / (w / h))))
    with tempfile.TemporaryDirectory(prefix="forge-parallax-klein-") as work:
        ref = Path(work) / "reference.png"
        Image.fromarray(rgb).save(ref)
        job = {"inputs": {"prompt": prompt, "model": model, "reference": str(ref), "shape": shape,
                          "seed": seed, "count": 1}, "outdir": work}
        say(f"Klein ({model}, {shape}): painting what the foreground hides")
        proc = subprocess.Popen([PYTHON, "-I", "-W", "ignore", str(SCRIPT)], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=work)
        proc.stdin.write(json.dumps(job))
        proc.stdin.close()
        for line in proc.stderr:   # Klein's progress, passed on
            line = line.rstrip()
            if line:
                say("  " + line[-200:])
        out = proc.stdout.read()
        proc.wait()
        if proc.returncode != 0:
            raise SystemExit(f"Klein stopped (exit code {proc.returncode})")
        result = json.loads(out.strip().splitlines()[-1])
        im = Image.open(Path(work) / result["files"][0]).convert("RGB")
        return np.array(im.resize((w, h), Image.LANCZOS))


def clean_magenta(rgb, hole=None):
    """Magenta Klein left behind painted out from round it (Telea): (picture, px found).
    Inside `hole` (the area it was asked to fill) a dulled mauve counts too: Klein often
    softens the magenta instead of painting over it."""
    import cv2
    from scipy import ndimage
    p = rgb.astype(np.int16)
    mag = (p[..., 0] > 180) & (p[..., 2] > 150) & (p[..., 1] < 90)
    if hole is not None:
        r, g, b = p[..., 0], p[..., 1], p[..., 2]
        mauve = hole & (r - g > 45) & (b - g > 25) & (np.abs(r - b) < 70)
        mag |= ndimage.binary_opening(mauve, iterations=2)
    if not mag.any():
        return rgb, 0
    grown = ndimage.binary_dilation(mag, iterations=4).astype(np.uint8)
    return cv2.inpaint(rgb.astype(np.uint8), grown, 7, cv2.INPAINT_TELEA), int(mag.sum())


if __name__ == "__main__":   # a manual check: klein.py <in.png> <out.png> "<prompt>"
    a = np.array(Image.open(sys.argv[1]).convert("RGB"))
    Image.fromarray(edit(a, sys.argv[3], say=lambda s: print(s, file=sys.stderr))).save(sys.argv[2])
