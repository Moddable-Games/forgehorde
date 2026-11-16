"""Trial: a parallax scene from Klein-filled layers, rendered with the parallax tool's
own renderer and web page so it compares with a normal run. Usage: assemble.py spec.json outdir
spec: {"layers": [{"image", "mask" (npy, or null = whole frame), "nearness"}], nearest first,
       "motion", "strength", "seconds"}"""
import json, math, shutil, sys
from pathlib import Path
import cv2, numpy as np
from PIL import Image
P = Path("/Applications/MAMP/htdocs/personal/forge/tools/parallax")
sys.path.insert(0, str(P))
import render
import weather
spec, out = json.load(open(sys.argv[1])), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
layers = []
for L in spec["layers"]:
    rgb = np.array(Image.open(L["image"]).convert("RGB"))
    if L.get("mask"):
        m = np.load(L["mask"]).astype(np.float32)
        a = cv2.GaussianBlur(m, (3, 3), 0.7)
    else:
        a = np.ones(rgb.shape[:2], np.float32)
    layers.append({"rgba": np.dstack([rgb, (a * 255).round().astype(np.uint8)]), "nearness": L["nearness"]})
h, w = layers[0]["rgba"].shape[:2]
reach = max(4, round(w * spec.get("strength", 3) / 100)); move = spec.get("motion", "drift"); seconds = spec.get("seconds", 6)
near, far = layers[0]["nearness"], layers[-1]["nearness"]
crop = render.crop_for(move, reach, w, h)
frames = round(seconds * 30)
sky = weather.make(spec.get("weather", "none"), w, h, frames, seconds)
render.write(out / "parallax-layers.mp4", lambda i: render.frame_layers(layers, render.motion(move, i / frames), reach, w, h, sky, i), frames, w, h, 30, crop)
web = []
for i, L in enumerate(layers):
    name = f"layer-{i + 1}.webp"
    Image.fromarray(L["rgba"], "RGBA").save(out / name, quality=90, method=5)
    web.append({"file": name, "factor": round(render.factor(L["nearness"], near, far), 3)})
(out / "scene.json").write_text(json.dumps({"width": w, "height": h, "reach": reach / w, "over": crop / (w - 2 * crop),
    "motion": move, "seconds": seconds, "zoom": render.ZOOM, "layers": web}, indent=1))
for part in ("parallax.html", "parallax.css", "parallax.js"):
    shutil.copy(P / "web" / part, out / part)
print("factors", [x["factor"] for x in web])
