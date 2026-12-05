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


CLOSE = "</think>"


class _ForcedThinking:
    """Some models think whatever the switch says (Qwen3 'Thinking' editions: their
    template opens <think> on every reply). With thinking off, Ollama then passes the
    reasoning through as answer text, ending in a bare </think>. This splits it back
    out: text up to </think> is thinking, the rest the answer. If no </think> ever
    comes, the text was the answer after all and is handed back as such."""

    def __init__(self):
        self.held = ""      # text not yet sure of: could hold the start of </think>
        self.seen = False   # past </think>: everything is answer
        self.thought = ""

    def feed(self, text):
        if self.seen:
            return [{"delta": text}]
        self.held += text
        cut = self.held.find(CLOSE)
        if cut >= 0:
            thinking, answer = self.held[:cut], self.held[cut + len(CLOSE):].lstrip("\n")
            self.seen, self.held = True, ""
            out = [{"thinking": thinking.replace("<think>", "")}] if thinking else []
            return out + ([{"delta": answer}] if answer else [])
        safe = len(self.held) - len(CLOSE)   # keep a tail that might be half a </think>
        if safe <= 0:
            return []
        piece, self.held = self.held[:safe], self.held[safe:]
        self.thought += piece
        return [{"thinking": piece.replace("<think>", "")}]

    def finish(self):
        if self.seen:
            return []
        # Never closed: it was all answer. The UI swaps its thinking back to the answer.
        return [{"replace": {"content": (self.thought + self.held).replace("<think>", ""), "thinking": ""}}]


async def unload(model):
    """Release a model now instead of after Ollama's 5 idle minutes."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(f"{SETTINGS['ollama_url']}/api/generate", json={"model": model, "keep_alive": 0})
    except httpx.HTTPError:
        pass


async def chat(model, messages, options=None, think=None, tools=None):
    """Yields {"delta": text} and {"thinking": text} pieces, then one {"done": stats}.
    A {"replace": {...}} piece, rare, resets the whole answer (see _ForcedThinking).
    tools: function definitions the model may call (assistant.py); its calls come as
    {"tool_calls": [{"function": {"name", "arguments"}}]}."""
    body = {"model": model, "messages": messages, "stream": True, "options": options or {}}
    if think is not None:
        body["think"] = think
    if tools:
        body["tools"] = tools
    forced = None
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
                if msg.get("tool_calls"):
                    yield {"tool_calls": msg["tool_calls"]}
                if msg.get("content"):
                    if think is False and forced is None and await _always_thinks(model):
                        forced = _ForcedThinking()
                    for piece in (forced.feed(msg["content"]) if forced else [{"delta": msg["content"]}]):
                        yield piece
                if part.get("done"):
                    if forced:
                        for piece in forced.finish():
                            yield piece
                    tokens = part.get("eval_count", 0)
                    secs = part.get("eval_duration", 0) / 1e9
                    yield {"done": {"tokens": tokens, "prompt_tokens": part.get("prompt_eval_count", 0),
                                    "seconds": round(part.get("total_duration", 0) / 1e9, 2),
                                    "load_seconds": round(part.get("load_duration", 0) / 1e9, 2),
                                    "tokens_per_s": round(tokens / secs, 1) if secs else None,
                                    "thinks_regardless": bool(forced and forced.seen)}}


_capabilities = {}


async def capabilities(model):
    """What the model can do, from Ollama's /api/show: completion, tools, vision, thinking..."""
    if model not in _capabilities:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                r = await client.post(f"{SETTINGS['ollama_url']}/api/show", json={"model": model})
            _capabilities[model] = r.json().get("capabilities") or []
        except (httpx.HTTPError, ValueError):
            return []
    return _capabilities[model]


_template_cache = {}


async def _always_thinks(model):
    """True when the model's chat template opens <think> on every reply, whatever the switch."""
    if model not in _template_cache:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                r = await client.post(f"{SETTINGS['ollama_url']}/api/show", json={"model": model})
            template = r.json().get("template", "")
            tail = template[template.rfind("<|im_start|>assistant"):] if "<|im_start|>assistant" in template else ""
            _template_cache[model] = "<think>" in tail and "IsThinkSet" not in tail
        except (httpx.HTTPError, ValueError):
            _template_cache[model] = False
    return _template_cache[model]


async def pull(job, outdir):
    """Job runner: `ollama pull` through Ollama's API, logging progress about every 5%.
    Resumes: Ollama keeps the layers it already has."""
    from .. import jobs
    name = job["params"]["name"]
    last, status = -5, ""
    async with httpx.AsyncClient(timeout=None) as client:
        async with client.stream("POST", f"{SETTINGS['ollama_url']}/api/pull", json={"model": name}) as r:
            if r.status_code != 200:
                raise RuntimeError(f"Ollama {r.status_code}: {(await r.aread()).decode()[:300]}")
            async for line in r.aiter_lines():
                if not line.strip():
                    continue
                part = json.loads(line)
                if part.get("error"):
                    raise RuntimeError(part["error"])
                total, done = part.get("total"), part.get("completed")
                if total and done is not None:
                    share = int(done * 100 / total)
                    if share >= last + 5:
                        last = share
                        jobs.log(job, f"{part.get('status', '')}: {share}% of {total / 1e9:.1f} GB")
                elif part.get("status") != status:
                    status = part["status"]
                    jobs.log(job, status)
    return {"files": [], "data": {"model": f"ollama:{name}"}}
