"""Depth map: a picture in, its depth out (near = bright), plus the picture cut
into depth layers (transparent PNGs, near to far) for parallax and elevation
tests. Depth code shared with the parallax tool (depth.py).
Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import depth   # noqa: E402


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    started = time.time()
    src = Image.open(inputs["image"]).convert("RGBA")
    d, name, licence, device = depth.estimate(src, inputs.get("model", "small"))
    Image.fromarray((d * 255).round().astype(np.uint8), "L").save(outdir / "depth.png")
    Image.fromarray((d * 65535).round().astype(np.uint16)).save(outdir / "depth16.png")
    files = ["depth.png", "depth16.png"]
    alpha = np.array(src.split()[3])
    count = int(inputs.get("layers", 3))
    if count > 1:
        for i, (mask, _) in enumerate(depth.bands(d, alpha, count)):
            layer = np.array(src).copy()
            layer[..., 3] = np.where(mask, alpha, 0)
            Image.fromarray(layer, "RGBA").save(outdir / f"layer-{i + 1}.png")
            files.append(f"layer-{i + 1}.png")
    took = round(time.time() - started, 1)
    print(f"{name} on {device}: {src.size[0]} x {src.size[1]} in {took} s, {count if count > 1 else 0} layers",
          file=sys.stderr, flush=True)
    print(json.dumps({"files": files, "data": {"model": name, "model_licence": licence, "device": device,
                                               "width": src.size[0], "height": src.size[1],
                                               "layers": count if count > 1 else 0, "seconds": took}}))


main()
