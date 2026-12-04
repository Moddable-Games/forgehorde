"""Prompt length in a model's own tokens, for tool forms that declare a token window
(`"max_tokens": 77, "tokenizer": "clip"` on a text input; docs/PLUGINS.md).

CLIP (SDXL, Animagine, Illustrious) reads 77 tokens: a start token, 75 for the words and an end
token. Words past that are never seen by the model. The tokenizer files come from the SDXL base
model already in the Hugging Face cache, so counting is exact and needs no download.
"""
from functools import lru_cache
from pathlib import Path

HUB = Path.home() / ".cache" / "huggingface" / "hub"
CLIP_REPO = "models--stabilityai--stable-diffusion-xl-base-1.0"


@lru_cache(maxsize=1)
def _clip():
    from transformers import CLIPTokenizerFast
    from transformers.utils import logging
    logging.set_verbosity_error()   # no "longer than the maximum" notice: measuring that is the point
    folders = sorted((HUB / CLIP_REPO / "snapshots").glob("*/tokenizer"))
    if not folders:
        raise FileNotFoundError("the SDXL tokenizer is not in the Hugging Face cache")
    return CLIPTokenizerFast.from_pretrained(str(folders[-1]))


def count(text: str, tokenizer: str = "clip", limit: int = 77, before: str = "", after: str = "") -> dict:
    """Tokens in the prompt the model gets (`before` + `text` + `after`: words a tool adds itself)
    and where it stops reading: `read` is the part of `text` it sees, `unread` the rest of `text`,
    `added_unread` true when the tool's own trailing words are cut too."""
    if tokenizer != "clip":
        raise ValueError(f"no tokenizer called {tokenizer!r}")
    tok = _clip()
    full = before + text + after
    enc = tok(full, add_special_tokens=False, return_offsets_mapping=True)
    room = limit - 2   # start and end tokens
    n = len(enc.input_ids)
    stop = enc.offset_mapping[room - 1][1] if n > room else len(full)   # first character never read
    start, end = len(before), len(before) + len(text)
    cut_at = min(max(stop, start), end)
    return {"tokens": n + 2, "limit": limit, "read": text[:cut_at - start], "unread": text[cut_at - start:],
            "added_unread": n > room and stop < len(full) and bool(after),
            "added": len(tok(before + after, add_special_tokens=False).input_ids) if (before or after) else 0,
            "counter": "CLIP tokenizer, exact"}
