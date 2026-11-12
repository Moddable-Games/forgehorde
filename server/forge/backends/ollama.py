"""Ollama backend: models pulled into the local Ollama service.

Uses Ollama's own /api/chat (streamed NDJSON), which reports token counts and
timings, so the UI and the bench can show tokens per second.
"""
import json

import httpx

from ..config import SETTINGS

NAME = "ollama"


async def models():
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{SETTINGS['ollama_url']}/api/tags")
            r.raise_for_status()
    except httpx.HTTPError:
        return []
    out = []
    for m in r.json().get("models", []):
        d = m.get("details", {})
        out.append({"id": f"ollama:{m['name']}", "backend": NAME, "name": m["name"],
                    "size_gb": round(m.get("size", 0) / 1e9, 1), "params": d.get("parameter_size"),
                    "quant": d.get("quantization_level"), "family": d.get("family")})
    return out


async def chat(model, messages, options=None, think=None):
    """Yields {"delta": text} and {"thinking": text} pieces, then one {"done": stats}."""
    body = {"model": model, "messages": messages, "stream": True, "options": options or {}}
    if think is not None:
        body["think"] = think
    async with httpx.AsyncClient(timeout=httpx.Timeout(600, connect=5)) as client:
        async with client.stream("POST", f"{SETTINGS['ollama_url']}/api/chat", json=body) as r:
            if r.status_code != 200:
                raise RuntimeError(f"Ollama {r.status_code}: {(await r.aread()).decode()[:300]}")
            async for line in r.aiter_lines():
                if not line:
                    continue
                part = json.loads(line)
                if "error" in part:
                    raise RuntimeError(part["error"])
                msg = part.get("message", {})
                if msg.get("thinking"):
                    yield {"thinking": msg["thinking"]}
                if msg.get("content"):
                    yield {"delta": msg["content"]}
                if part.get("done"):
                    tokens = part.get("eval_count", 0)
                    secs = part.get("eval_duration", 0) / 1e9
                    yield {"done": {"tokens": tokens, "prompt_tokens": part.get("prompt_eval_count", 0),
                                    "seconds": round(part.get("total_duration", 0) / 1e9, 2),
                                    "load_seconds": round(part.get("load_duration", 0) / 1e9, 2),
                                    "tokens_per_s": round(tokens / secs, 1) if secs else None}}
