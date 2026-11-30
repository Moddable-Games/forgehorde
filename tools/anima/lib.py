"""Anima (CircleStone Labs) in diffusers, shared by the Anima tool and the Redraw tool.

The Diffusers repo (Anima-Base-v1.0-Diffusers) gives the pipeline, text encoder (Qwen3 0.6B),
tokenizers and VAE; a ComfyUI checkpoint (Anima aesthetic or turbo) gives the transformer
(original Cosmos names under model.diffusion_model.) and the text conditioner (llm_adapter.*).
Pictures are decoded and encoded by TAEHV's taew2_1 (MIT), the tiny Wan 2.1 autoencoder that
also fits Qwen-Image's VAE: about a second instead of 72 s and 10 GB more memory for the full
VAE. On a 16 GB Mac Anima tops out at about 0.6 MP (768 x 768, 640 x 960): bigger swaps.

Setups from the 2026-11-21 trial: "turbo-lora" (aesthetic + the turbo LoRA, 10 steps, guidance 1,
about 2 min, the default), "aesthetic" (28 steps, guidance 5, about 4 min), "turbo" (the turbo
checkpoint, 10 steps, guidance 1), "boost" (aesthetic + the high-res aesthetic boost LoRA, 20
steps, guidance 4). Weights from the local Hugging Face cache only.
"""
import glob
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")

import numpy as np
import torch
from PIL import Image

HUB = Path(os.environ.get("HF_HUB_CACHE", Path.home() / ".cache/huggingface/hub"))
TAE = Path.home() / ".local/share/forge/tae/taew2_1.safetensors"
DTYPE = torch.bfloat16
DEVICE = "mps" if torch.backends.mps.is_available() else "cpu"
SETUPS = {"turbo-lora": dict(ckpt="aesthetic-v1.1", lora="turbo-lora-v0.2", steps=10, cfg=1.0),
          "aesthetic": dict(ckpt="aesthetic-v1.1", steps=28, cfg=5.0),
          "turbo": dict(ckpt="turbo-v1.1", steps=10, cfg=1.0),
          "boost": dict(ckpt="aesthetic-v1.1", lora="highres-aesthetic-boost", steps=20, cfg=4.0)}
LICENCE = ("Anima and its official LoRAs: CircleStone Labs Non-Commercial License v1.0 (the model is non-commercial; "
           "the licence says outputs are not derivatives and the model card says generated images may be used "
           "commercially); TAEHV: MIT")
MAX_PIXELS = 0.62e6


def _one(pattern):
    found = sorted(glob.glob(str(HUB / pattern)))
    if not found:
        raise SystemExit(f"not in the local cache: {pattern}")
    return found[-1]


def load(setup="turbo-lora"):
    """The pipeline for a setup, its guidance and LoRA applied."""
    from safetensors.torch import load_file
    from diffusers import AnimaTextConditioner, ClassifierFreeGuidance, CosmosTransformer3DModel, ModularPipeline
    s = SETUPS[setup]
    repo = _one("models--circlestone-labs--Anima-Base-v1.0-Diffusers/snapshots/*")
    sd = load_file(_one(f"models--circlestone-labs--Anima/snapshots/*/split_files/diffusion_models/anima-{s['ckpt']}.safetensors"))
    adapter = {k.split("llm_adapter.", 1)[1]: v.to(DTYPE) for k, v in sd.items() if ".llm_adapter." in k}
    net = {"net." + k[len("model.diffusion_model."):]: v for k, v in sd.items() if ".llm_adapter." not in k}
    del sd
    cond = AnimaTextConditioner.from_pretrained(repo, subfolder="text_conditioner", torch_dtype=DTYPE)
    missing, unexpected = cond.load_state_dict(adapter, strict=False)
    if missing or unexpected:
        raise SystemExit(f"the checkpoint's text conditioner does not match ({missing[:2]} {unexpected[:2]})")
    transformer = CosmosTransformer3DModel.from_single_file(net, config=repo, subfolder="transformer", torch_dtype=DTYPE)
    pipe = ModularPipeline.from_pretrained(repo)
    pipe.load_components(names=[n for n in pipe.pretrained_component_names if n not in ("transformer", "text_conditioner")], torch_dtype=DTYPE)
    pipe.update_components(transformer=transformer, text_conditioner=cond)
    pipe.to(DEVICE)
    pipe.update_components(guider=ClassifierFreeGuidance(guidance_scale=s["cfg"]))
    if s.get("lora"):
        pipe.load_lora_weights(_one(f"models--circlestone-labs--Anima-Official-LoRAs/snapshots/*/anima-{s['lora']}.safetensors"), adapter_name="setup")
    return pipe


_tae = {}


def _taehv():
    if "m" not in _tae:
        sys.path.insert(0, str(Path(__file__).parent))
        from taehv import TAEHV
        if not TAE.exists():
            raise SystemExit(f"the tiny decoder is missing: {TAE} (madebyollin/taehv taew2_1.safetensors)")
        _tae["m"] = TAEHV(str(TAE)).to(DEVICE, torch.float16).eval()
    return _tae["m"]


def decode(latents):
    """Anima's latents (N, C, T, H, W, normalised) to a picture."""
    with torch.no_grad():
        frames = _taehv().decode_video(latents.permute(0, 2, 1, 3, 4).to(DEVICE, torch.float16), parallel=True, show_progress_bar=False)
    return Image.fromarray((frames[0, -1].clamp(0, 1).permute(1, 2, 0).float().cpu().numpy() * 255).round().astype("uint8"))


def encode(img):
    """A picture to Anima's normalised latents (N, C, 1, H, W)."""
    x = torch.from_numpy(np.array(img.convert("RGB"))).float().div(255).permute(2, 0, 1)[None, None]
    with torch.no_grad():
        lat = _taehv().encode_video(x.to(DEVICE, torch.float16), parallel=True, show_progress_bar=False)
    return lat.permute(0, 2, 1, 3, 4).to(DTYPE)


def fit(img):
    """The picture at Anima's ceiling (about 0.6 MP), sides a multiple of 64, its own proportions."""
    scale = (MAX_PIXELS / (img.width * img.height)) ** 0.5
    w, h = (max(384, int(side * scale / 64) * 64) for side in img.size)
    return img.resize((w, h), Image.LANCZOS)


def draw(pipe, setup, prompt, negative, seed, width, height, image=None, strength=None):
    """One picture: from words, or (image and strength) redrawn from a picture of width x height."""
    kw = dict(prompt=prompt, negative_prompt=negative, num_inference_steps=SETUPS[setup]["steps"], height=height, width=width,
              generator=torch.Generator("cpu").manual_seed(seed), output="latents")
    if image is not None:
        kw.update(image_latents=encode(image), strength=strength)
    return decode(pipe(**kw))
