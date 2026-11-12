"""OpenAI-compatible endpoint: /v1/models and /v1/chat/completions.

So any tool that speaks the OpenAI API (Aider, Continue, Codex, Open WebUI,
the openai Python package) can use the local models: point its base URL at
http://127.0.0.1:8765/v1 and give a ForgeHorde key with the `chat` scope as
the API key. Model names are ForgeHorde ids (ollama:qwen3.5:9b,
mlx:mlx-community/...). Calls are audited like every other call.

Covered: messages (system, user, assistant; text parts), stream true or
false, temperature, top_p, max_tokens / max_completion_tokens, stop, seed.
Not covered: tools / function calling, images, n > 1, logprobs; a request
that needs them gets a 400 naming the field, never a silent wrong answer.
Thinking models: reasoning is left out of `content` and sent as
`reasoning_content` (the field several OpenAI-style servers use).
"""
import json
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict

from . import backends
from .auth import Caller, scoped

v1 = APIRouter(prefix="/v1")
UNSUPPORTED = ("tools", "functions", "tool_choice", "logprobs", "top_logprobs")


@v1.get("/models")
async def models(c: Caller = Depends(scoped("chat"))):
    found = await backends.all_models()
    return {"object": "list", "data": [{"id": m["id"], "object": "model", "created": 0, "owned_by": "local"}
                                       for m in found if m.get("downloaded") is not False]}


class Completion(BaseModel):
    model_config = ConfigDict(extra="allow")
    model: str
    messages: list[dict]
    stream: bool = False
    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int | None = None
    max_completion_tokens: int | None = None
    stop: str | list[str] | None = None
    seed: int | None = None
    n: int = 1


def _text(content):
    """OpenAI content: a string, or a list of parts; only text parts are understood."""
    if isinstance(content, str) or content is None:
        return content or ""
    parts = []
    for part in content:
        if part.get("type") != "text":
            raise HTTPException(400, f"message part type '{part.get('type')}' is not supported here (text only)")
        parts.append(part.get("text", ""))
    return "\n".join(parts)


def _request(body: Completion):
    extra = body.model_extra or {}
    for name in UNSUPPORTED:
        if extra.get(name):
            raise HTTPException(400, f"'{name}' is not supported by ForgeHorde's endpoint yet")
    if body.n != 1:
        raise HTTPException(400, "only n = 1 is supported")
    try:
        backends.split(body.model)
    except ValueError as e:
        raise HTTPException(404, str(e))
    messages = []
    for m in body.messages:
        role = "system" if m.get("role") == "developer" else m.get("role")
        if role not in ("system", "user", "assistant"):
            raise HTTPException(400, f"message role '{m.get('role')}' is not supported")
        messages.append({"role": role, "content": _text(m.get("content"))})
    options = {}
    if body.temperature is not None:
        options["temperature"] = body.temperature
    if body.top_p is not None:
        options["top_p"] = body.top_p
    if limit := body.max_completion_tokens or body.max_tokens:
        options["num_predict"] = limit
    if body.stop:
        options["stop"] = [body.stop] if isinstance(body.stop, str) else body.stop
    if body.seed is not None:
        options["seed"] = body.seed
    return messages, options


def _usage(stats):
    p, t = stats.get("prompt_tokens", 0), stats.get("tokens", 0)
    return {"prompt_tokens": p, "completion_tokens": t, "total_tokens": p + t}


@v1.post("/chat/completions")
async def completions(body: Completion, c: Caller = Depends(scoped("chat"))):
    messages, options = _request(body)
    cid, made = f"chatcmpl-{uuid.uuid4().hex[:24]}", int(time.time())
    head = {"id": cid, "created": made, "model": body.model}

    if not body.stream:
        answer = {"content": "", "thinking": "", "stats": {}}
        try:
            async for piece in backends.chat(body.model, messages, options):
                backends.absorb(answer, piece)
        except RuntimeError as e:
            raise HTTPException(502, str(e))
        message = {"role": "assistant", "content": answer["content"]}
        if answer["thinking"]:
            message["reasoning_content"] = answer["thinking"]
        stop = "length" if options.get("num_predict") and answer["stats"].get("tokens", 0) >= options["num_predict"] else "stop"
        return head | {"object": "chat.completion",
                       "choices": [{"index": 0, "message": message, "finish_reason": stop}],
                       "usage": _usage(answer["stats"])}

    async def events():
        def chunk(delta, finish=None, **more):
            return "data: " + json.dumps(head | {"object": "chat.completion.chunk",
                                                 "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]} | more) + "\n\n"
        yield chunk({"role": "assistant", "content": ""})
        stats = {}
        try:
            async for piece in backends.chat(body.model, messages, options):
                if piece.get("delta"):
                    yield chunk({"content": piece["delta"]})
                if piece.get("thinking"):
                    yield chunk({"reasoning_content": piece["thinking"]})
                if "replace" in piece and piece["replace"].get("content"):
                    yield chunk({"content": piece["replace"]["content"]})   # reasoning that never closed was the answer
                if "done" in piece:
                    stats = piece["done"]
        except RuntimeError as e:
            yield "data: " + json.dumps({"error": {"message": str(e), "type": "backend_error"}}) + "\n\n"
            return
        stop = "length" if options.get("num_predict") and stats.get("tokens", 0) >= options["num_predict"] else "stop"
        yield chunk({}, stop, usage=_usage(stats))
        yield "data: [DONE]\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
