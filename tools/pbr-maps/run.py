"""PBR maps: one picture of a surface or object -> the texture maps a PBR material needs.

Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

  stablematerials, matfuse           material generators: a new tileable material from the
                                     picture (generators.py)
  pbrify (default)                   PBRify Remix (Kim2091, CC0, trained only on ambientCG's
                                     CC0 textures): normal, roughness and height from the
                                     texture itself, under a second each; base colour is the
                                     picture, metallic zero. Optional 4x upscale first (same set).
                                     Weights: tools/pbr-maps/fetch_pbrify.py

  base colour, roughness, metallic   Marigold IID Appearance v1-1 (prs-eth, diffusers, OpenRAIL++):
                                     the picture's own colour with the lighting taken out
  normal                             Marigold Normals v1-1 (same licence), or from the height
                                     (filters only)
  height                             the normals integrated (Frankot-Chellappa), or the
                                     picture's brightness (filters only)
  ambient occlusion                  cavities in the height, filtered
  ORM                                glTF's packed map: occlusion (R), roughness (G), metallic (B)

Normals are OpenGL / glTF style (green up). "filters" runs no model at all (seconds, no
download): good for flat textures, useless for objects. With `seamless` every map is made to
tile (each blended with itself shifted by half, so edges meet). Writes maps.jpg (all maps side
by side, the Gallery item), each map as PNG, and scene.html (the material on a sphere and a
tile under HDR-like room lighting, three.js; shown in a sandboxed frame).
"""
import base64
import io
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

APPEARANCE = "prs-eth/marigold-iid-appearance-v1-1"
NORMALS = "prs-eth/marigold-normals-v1-1"
LICENCE = ("PBRify Remix: CC0 (github.com/Kim2091/PBRify_Remix LICENSE, read 2026-11-29); Marigold models: OpenRAIL++ "
           "(Hugging Face licence tags, read 2026-11-28); filters: our own code.")
PBRIFY = Path(__file__).resolve().parents[2] / ".cache" / "models" / "pbrify" / "PBRify_Remix-1.7.2" / "Models"


def device():
    import torch
    return "mps" if torch.backends.mps.is_available() else "cpu"


def pipe(cls_name, repo, dev):
    import torch
    import diffusers
    cls = getattr(diffusers, cls_name)
    dtype = torch.float16 if dev != "cpu" else torch.float32
    p = cls.from_pretrained(repo, variant="fp16", torch_dtype=dtype)
    return p.to(dev)


def free(p):
    import gc
    import torch
    del p
    gc.collect()
    if torch.backends.mps.is_available():
        torch.mps.empty_cache()


def to01(a):
    a = np.asarray(a, dtype=np.float32)
    return a / 255.0 if a.max() > 1.5 else a


def appearance(img, steps, res, dev, seed):
    """{albedo: HxWx3, roughness: HxW, metallic: HxW} in 0..1."""
    import torch
    p = pipe("MarigoldIntrinsicsPipeline", APPEARANCE, dev)
    g = torch.Generator(device="cpu").manual_seed(seed)
    out = p(img, num_inference_steps=steps, ensemble_size=1, processing_resolution=res, generator=g, output_type="np")
    vis = p.image_processor.visualize_intrinsics(out.prediction, p.target_properties)[0]
    free(p)
    albedo = to01(vis["albedo"])[..., :3]
    rough = to01(vis["roughness"])
    metal = to01(vis["metallicity"])
    rough = rough[..., 0] if rough.ndim == 3 else rough
    metal = metal[..., 0] if metal.ndim == 3 else metal
    return {"albedo": albedo, "roughness": rough, "metallic": metal}


def normals_model(img, steps, res, dev, seed):
    """HxWx3 unit normals, x right, y up, z towards the viewer."""
    import torch
    p = pipe("MarigoldNormalsPipeline", NORMALS, dev)
    g = torch.Generator(device="cpu").manual_seed(seed)
    out = p(img, num_inference_steps=steps, ensemble_size=1, processing_resolution=res, generator=g, output_type="np")
    free(p)
    n = np.asarray(out.prediction[0], dtype=np.float32)
    if n.shape[0] == 3:
        n = n.transpose(1, 2, 0)
    return n / np.maximum(1e-6, np.linalg.norm(n, axis=2, keepdims=True))


def pbrify_models():
    if not (PBRIFY / "1x-PBRify_NormalV3.pth").exists():
        raise SystemExit("PBRify Remix is not installed: run .venv/bin/python tools/pbr-maps/fetch_pbrify.py "
                         "(or the audio runtime's python), about 117 MB")
    from spandrel import ModelLoader
    return lambda name: ModelLoader().load_from_file(str(PBRIFY / name))


def pbrify_run(model, rgb, dev):
    """One PBRify model over the whole picture (HxWx3, 0..1) -> HxWx3 (the models are small: a
    2048 px map fits at once)."""
    import torch
    model = model.to(dev).eval()
    x = torch.from_numpy(np.ascontiguousarray(rgb.transpose(2, 0, 1)))[None].float().to(dev)
    with torch.no_grad():
        y = model(x)
    return y[0].permute(1, 2, 0).clamp(0, 1).cpu().numpy()


def pbrify(rgb, dev, upscale):
    """{albedo, normal (unit, OpenGL), roughness, height} from PBRify Remix."""
    load = pbrify_models()
    if upscale:
        rgb = pbrify_run(load("4x-PBRify-UpscalerV4.safetensors"), rgb, dev)
    n = pbrify_run(load("1x-PBRify_NormalV3.pth"), rgb, dev) * 2 - 1
    n /= np.maximum(1e-6, np.linalg.norm(n, axis=2, keepdims=True))
    rough = pbrify_run(load("1x-PBRify_RoughnessV2.pth"), rgb, dev).mean(axis=2)
    height = pbrify_run(load("1x-PBRify_Height.pth"), rgb, dev).mean(axis=2)
    height = (height - height.min()) / max(1e-6, height.max() - height.min())
    return {"albedo": rgb, "normal": n, "roughness": rough, "height": height}


def height_from_normals(n):
    """Frankot-Chellappa: the surface whose slopes best match the normals (periodic, so it
    suits tiling textures), 0..1."""
    nz = np.maximum(n[..., 2], 0.15)
    p, q = -n[..., 0] / nz, n[..., 1] / nz          # dz/dx, dz/dy (image y grows downwards)
    h, w = p.shape
    wx = np.fft.fftfreq(w) * 2 * np.pi
    wy = np.fft.fftfreq(h) * 2 * np.pi
    u, v = np.meshgrid(wx, wy)
    denom = u ** 2 + v ** 2
    denom[0, 0] = 1
    z = np.fft.ifft2((-1j * u * np.fft.fft2(p) + 1j * v * np.fft.fft2(q)) / denom).real
    z -= z.min()
    return z / max(1e-6, z.max())


def blur(a, radius):
    """Three box blurs wrapping round the edges (close to a Gaussian; tiling maps stay tiled)."""
    r = max(1, int(radius))
    for _ in range(3):
        for axis in (0, 1):
            c = np.cumsum(np.concatenate([a.take(range(-r - 1, 0), axis), a, a.take(range(0, r), axis)], axis), axis)
            n = a.shape[axis]
            a = (c.take(range(2 * r + 1, 2 * r + 1 + n), axis) - c.take(range(0, n), axis)) / (2 * r + 1)
    return a


def delight(rgb, albedo):
    """The picture with its lighting taken out, using the model's albedo only for the broad shading
    (the ratio of their blurred brightness): every pixel of the picture's own detail and colour
    is kept, where the model's albedo alone washes dark textures out."""
    w = np.array([0.299, 0.587, 0.114], dtype=np.float32)
    shade = np.maximum(blur(rgb @ w, 24), 0.02) / np.maximum(blur(albedo @ w, 24), 0.02)
    shade /= np.median(shade)                          # only uneven lighting comes out: overall brightness stays
    out = rgb / np.clip(shade, 0.35, 3)[..., None]
    return np.clip(out, 0, 1)


def height_from_picture(rgb):
    lum = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    big = blur(lum, 24)
    h = np.clip(lum - big + 0.5, 0, 1)            # local brightness: lighting gradients out
    h -= h.min()
    return h / max(1e-6, h.max())


def normals_from_height(h, strength):
    gy, gx = np.gradient(h * strength * h.shape[1] / 64)
    n = np.dstack([-gx, gy, np.ones_like(h)])
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def ambient_occlusion(h):
    """Cavities: how far each point sits below the average of its neighbourhood."""
    out = np.ones_like(h)
    for radius, weight in ((4, 0.5), (12, 0.35), (32, 0.15)):
        out -= weight * np.clip((blur(h, radius) - h) * 4, 0, 1)
    return np.clip(out, 0, 1)


def seamless(a, band=0.3):
    """Tiling in two passes, one axis at a time: the map blended with itself shifted by half along
    that axis, the shifted copy weighted only near the edges (its own seam, now in the middle,
    gets no weight, so no cross is left where the passes meet)."""
    for axis in (1, 0):
        n = a.shape[axis]
        t = np.abs(np.linspace(-1, 1, n))
        w = np.clip((t - (1 - band)) / band, 0, 1)
        w = w * w * (3 - 2 * w)                        # smoothstep
        shape = [1] * a.ndim
        shape[axis] = n
        w = w.reshape(shape)
        a = a * (1 - w) + np.roll(a, n // 2, axis) * w
    return a


def save(a, path):
    a = np.clip(a, 0, 1)
    Image.fromarray((a * 255).round().astype(np.uint8)).save(path)


def data_url(path):
    buf = io.BytesIO()
    Image.open(path).save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def contact(maps, outdir, names):
    tiles = []
    for key, label in names:
        im = Image.open(outdir / f"{key}.png").convert("RGB").resize((320, 320))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, 320, 22], fill=(0, 0, 0))
        d.text((6, 5), label, fill=(255, 255, 255))
        tiles.append(im)
    cols = 4
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 320, rows * 320), (40, 40, 40))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * 320, (i // cols) * 320))
    sheet.save(outdir / "maps.jpg", quality=90)


def scene_page(outdir, tiled):
    urls = {k: data_url(outdir / f"{k}.png") for k in ("basecolor", "normal", "orm", "height")}
    template = (Path(__file__).parent / "scene.html").read_text()
    page = template.replace("__MAPS__", json.dumps(urls)).replace("__REPEAT__", "3" if tiled else "1")
    (outdir / "scene.html").write_text(page)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    started = time.time()
    method = inputs.get("method", "pbrify")
    upscale = inputs.get("upscale") == "yes"
    res = int(inputs.get("resolution", 768))
    steps = int(inputs.get("steps", 4))
    seed = int(inputs.get("seed", 0) or 0)
    tile = inputs.get("seamless") == "yes"
    src = Image.open(inputs["image"]).convert("RGB")
    scale = min(1, int(inputs.get("size", 1024)) / max(src.size))
    if scale < 1:
        src = src.resize((round(src.width * scale), round(src.height * scale)), Image.LANCZOS)
    rgb = np.asarray(src, np.float32) / 255
    notes, dev = [], None
    if method == "pbrify":
        dev = device()
        # the 4x upscaler is for small textures: only when it brings the picture nearer the map size
        up = upscale and max(src.size) * 2 <= int(inputs.get("size", 1024))
        if upscale and not up:
            notes.append("upscale skipped: the picture is already near the map size")
        r = pbrify(rgb, dev, up)
        albedo, n, rough, height = r["albedo"], r["normal"], r["roughness"], r["height"]
        if up:
            limit = int(inputs.get("size", 1024))
            k = min(1, limit / max(albedo.shape[:2]))
            if k < 1:
                size = (round(albedo.shape[1] * k), round(albedo.shape[0] * k))
                fit = lambda x: np.asarray(Image.fromarray((np.clip(x, 0, 1) * 255).astype(np.uint8)).resize(size, Image.LANCZOS), np.float32) / 255
                albedo, rough, height = fit(albedo), fit(rough), fit(height)
                n = fit((n + 1) / 2) * 2 - 1
                n /= np.maximum(1e-6, np.linalg.norm(n, axis=2, keepdims=True))
            src = Image.fromarray((np.clip(albedo, 0, 1) * 255).astype(np.uint8))
        metal = np.zeros_like(rough)
        notes.append("PBRify gives no metallic map: metallic is zero")
    elif method in ("stablematerials", "matfuse"):
        sys.path.insert(0, str(Path(__file__).resolve().parent))   # tools run isolated (-I): our own module
        import generators
        dev = device()
        size = (src.width, src.height)
        r = getattr(generators, method)(src, size, seed, dev)
        albedo, n, rough, metal = r["albedo"], r["normal"], r["roughness"], r["metallic"]
        height = r.get("height")
        if height is None:
            height = height_from_normals(n)
        notes.append("a new material made from the picture, not maps of it")
    elif method == "marigold":
        dev = device()
        a = appearance(src, steps, res, dev, seed)
        albedo, rough, metal = a["albedo"], a["roughness"], a["metallic"]
        n = normals_model(src, steps, res, dev, seed)
        size = (src.width, src.height)
        fit = lambda x: np.asarray(Image.fromarray((np.clip(x, 0, 1) * 255).astype(np.uint8)).resize(size, Image.BICUBIC), np.float32) / 255
        albedo, rough, metal = fit(albedo), fit(rough), fit(metal)
        albedo = delight(rgb, albedo)
        metal = np.clip((metal - 0.45) / 0.3, 0, 1)    # metal is nearly all or nothing: weak readings are noise
        n = fit((n + 1) / 2) * 2 - 1
        detail = normals_from_height(height_from_picture(rgb), float(inputs.get("strength", 2)))
        n = np.dstack([n[..., :2] * 3 + detail[..., :2], n[..., 2] * detail[..., 2]])
        n /= np.maximum(1e-6, np.linalg.norm(n, axis=2, keepdims=True))
        height = height_from_normals(n)
    else:
        albedo = rgb
        height = height_from_picture(rgb)
        n = normals_from_height(height, float(inputs.get("strength", 2)))
        lum = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
        rough = np.clip(0.95 - 0.5 * (lum - lum.mean()), 0.3, 1)   # darker, rougher: a guess, said so below
        metal = np.zeros_like(lum)
        notes.append("filters only: roughness is guessed from brightness and metallic is zero")
    ao = ambient_occlusion(height)
    maps = {"basecolor": albedo, "normal": (n + 1) / 2, "roughness": rough, "metallic": metal, "height": height, "ao": ao}
    if tile:
        maps = {k: seamless(v) for k, v in maps.items()}
    maps["orm"] = np.dstack([maps["ao"], maps["roughness"], maps["metallic"]])
    for k, v in maps.items():
        save(v, outdir / f"{k}.png")
    names = [("basecolor", "Base colour"), ("normal", "Normal (OpenGL)"), ("roughness", "Roughness"), ("metallic", "Metallic"),
             ("height", "Height"), ("ao", "Ambient occlusion"), ("orm", "ORM (glTF)")]
    src.save(outdir / "source.png")
    contact(maps, outdir, [("source", "Picture")] + names)
    scene_page(outdir, tile)
    took = round(time.time() - started, 1)
    stats = {"roughness_mean": round(float(maps["roughness"].mean()), 3), "metallic_mean": round(float(maps["metallic"].mean()), 3)}
    print(f"{method} on {dev or 'cpu'}: {src.width} x {src.height} in {took} s, {stats}", file=sys.stderr)
    files = ["maps.jpg", "scene.html", "source.png"] + [f"{k}.png" for k, _ in names]
    model = {"pbrify": "PBRify Remix 1.7.2 (Normal V3, Roughness V2, Height" + (", Upscaler V4)" if upscale else ")"),
             "marigold": "Marigold IID Appearance v1-1 + Normals v1-1",
             "stablematerials": "StableMaterials (LCM, 4 steps)", "matfuse": "MatFuse (image + own edges + palette)"}.get(method, "Filters (no model)")
    print(json.dumps({"files": files, "data": {"model": model, "model_licence": LICENCE, "device": dev, "method": method,
                                                "width": src.width, "height": src.height, "seamless": tile, "steps": steps,
                                                "resolution": res, "notes": notes, **stats, "took_seconds": took}}))


if __name__ == "__main__":
    main()
