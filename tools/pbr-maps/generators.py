"""The two material generators the pbr-maps tool can also run (picked by `method`). Both make a
new tileable material *from* the picture rather than maps *of* it (compared on four game
textures, 2026-11-29: see the tool's method help).

  StableMaterials (gvecchio, OpenRAIL; LCM U-Net, 4 steps, 512 px): image prompt -> basecolor,
      normal, height, roughness, metallic. Often a different material in the picture's spirit.
  MatFuse (gvecchio, MIT; 50 steps, 256 px): image + the picture's own edges as the sketch +
      its five main colours -> diffuse, normal, roughness, specular. Keeps the layout loosely.

Both pipelines are the authors' own code from their Hugging Face repos (trust_remote_code,
read 2026-11-29: diffusers and torch only, no network beyond loading weights).
"""
import sys
import types

import numpy as np
from PIL import Image


def _rgb(im, size):
    return np.asarray(im.convert("RGB").resize(size, Image.LANCZOS), np.float32) / 255


def stablematerials(picture, size, seed, dev):
    """{albedo, normal (unit, OpenGL), roughness, metallic, height} at `size` (w, h)."""
    import torch
    from diffusers import DiffusionPipeline, LCMScheduler, UNet2DConditionModel
    unet = UNet2DConditionModel.from_pretrained("gvecchio/StableMaterials", subfolder="unet_lcm", torch_dtype=torch.float16)
    pipe = DiffusionPipeline.from_pretrained("gvecchio/StableMaterials", trust_remote_code=True, unet=unet,
                                             torch_dtype=torch.float16).to(dev)
    pipe.scheduler = LCMScheduler.from_config(pipe.scheduler.config)
    m = pipe(prompt=picture, guidance_scale=1.0, tileable=True, num_images_per_prompt=1, num_inference_steps=4,
             generator=torch.Generator("cpu").manual_seed(seed)).images[0]
    n = _rgb(m.normal, size) * 2 - 1
    return {"albedo": _rgb(m.basecolor, size), "normal": n / np.maximum(1e-6, np.linalg.norm(n, axis=2, keepdims=True)),
            "roughness": _rgb(m.roughness, size).mean(axis=2), "metallic": _rgb(m.metallic, size).mean(axis=2),
            "height": _rgb(m.height, size).mean(axis=2)}


def _clip_standin():
    """MatFuse's encoders call OpenAI's `clip` package (clip.load("ViT-B/16").visual) and
    sentence-transformers' clip-ViT-B-16 (.encode). Both are the same OpenAI CLIP ViT-B/16
    model, which transformers loads from openai/clip-vit-base-patch16: projected image and text
    embeddings are what those two return, so no extra packages are needed."""
    import torch
    from transformers import CLIPTextModelWithProjection, CLIPTokenizer, CLIPVisionModelWithProjection
    repo = "openai/clip-vit-base-patch16"

    class Visual(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.m = CLIPVisionModelWithProjection.from_pretrained(repo)

        def forward(self, x):
            return self.m(pixel_values=x).image_embeds

    def load(name, device="cpu", jit=False):
        return types.SimpleNamespace(visual=Visual().to(device).eval()), None

    class Sentences:
        def __init__(self, name):
            self.tok = CLIPTokenizer.from_pretrained(repo)
            self.m = CLIPTextModelWithProjection.from_pretrained(repo).eval()

        def eval(self):
            return self

        def encode(self, texts, convert_to_tensor=True):
            with torch.no_grad():
                return self.m(**self.tok(list(texts), padding=True, truncation=True, return_tensors="pt")).text_embeds

    sys.modules.setdefault("clip", types.SimpleNamespace(load=load))
    sys.modules.setdefault("sentence_transformers", types.SimpleNamespace(SentenceTransformer=Sentences))


def matfuse(picture, size, seed, dev):
    """{albedo, normal (unit, OpenGL), roughness, metallic} at `size` (w, h); height is left
    to the caller (from the normals)."""
    import torch
    from diffusers import DiffusionPipeline
    _clip_standin()
    pipe = DiffusionPipeline.from_pretrained("gvecchio/MatFuse", trust_remote_code=True, torch_dtype=torch.float32).to(dev)
    grey = np.asarray(picture.convert("L").resize((256, 256)), np.float32)
    gy, gx = np.gradient(grey)
    edges = Image.fromarray((np.hypot(gx, gy) > 18).astype(np.uint8) * 255)
    colours = sorted(picture.convert("RGB").quantize(5).convert("RGB").getcolors(256 * 256), reverse=True)[:5]
    palette = [tuple(int(c) for c in rgb) for _, rgb in colours]
    r = pipe(image=picture.convert("RGB"), sketch=edges, palette=palette, num_inference_steps=50, guidance_scale=4.0,
             generator=torch.Generator(dev).manual_seed(seed))
    n = _rgb(r["normal"][0], size) * 2 - 1
    spec = _rgb(r["specular"][0], size).mean(axis=2)
    return {"albedo": _rgb(r["diffuse"][0], size), "normal": n / np.maximum(1e-6, np.linalg.norm(n, axis=2, keepdims=True)),
            "roughness": _rgb(r["roughness"][0], size).mean(axis=2),
            "metallic": np.clip((spec - 0.5) / 0.3, 0, 1)}   # bright specular read as metal
