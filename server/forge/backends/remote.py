"""Remote backend: any server that speaks the OpenAI chat API.

A self-hosted vLLM or llama.cpp server (or a bigger GPU box later) appears in
ForgeHorde as models beside the local ones, so Chat, Compare, the bench and
agents never need to know where a model runs.

Servers are listed in settings (`forge.json`):

    "remote_servers": {
        "gpu-box": {"url": "http://10.0.0.5:8000/v1", "keychain": "forge-remote-gpu-box"},
        "llamacpp": {"url": "http://127.0.0.1:8080/v1", "models": ["qwen3.5-27b"]}
    }

`url` is the API base (the part before /models and /chat/completions).
`keychain` names a Keychain service holding the server's bearer key (read when
needed, never written to a file). `models` pins the list; without it the
server's own /models answer is used.

Model ids are `remote:<server>:<model>`, so model names may hold slashes or colons.
"""
import json
import subprocess
import time

import httpx

from ..config import SETTINGS

NAME = "remote"


def _servers():
    return SETTINGS.get("remote_servers") or {}


def _headers(server):
    """Bearer key from the Keychain when the server has one. Read through `security`
    (the key goes to stdout, never into an argument)."""
    service = server.get("keychain")
    if not service:
        return {}
    found = subprocess.run(["security", "find-generic-password", "-s", service, "-w"],
                           capture_output=True, text=True)
    if found.returncode != 0:
        raise RuntimeError(f"no Keychain entry {service} for this remote server")
    return {"Authorization": f"Bearer {found.stdout.strip()}"}


def _base(server):
    return server["url"].rstrip("/")


async def models():
    out = []
    for label, server in _servers().items():
        names = server.get("models")
        if not names:
            try:
                async with httpx.AsyncClient(timeout=5) as client:
                    r = await client.get(f"{_base(server)}/models", headers=_headers(server))
                    r.raise_for_status()
                names = [m["id"] for m in r.json().get("data", [])]
            except (httpx.HTTPError, RuntimeError, ValueError, KeyError):
                continue   # an unreachable server lists nothing, like Ollama when it is stopped
        for name in names:
            out.append({"id": f"{NAME}:{label}:{name}", "backend": NAME, "name": f"{name} ({label})",
                        "server": label})
    return out


def split(name):
    """"<server>:<model>" -> (server settings, model name)."""
    label, _, model = name.partition(":")
    servers = _servers()
    if label not in servers or not model:
        raise ValueError(f"unknown remote model {name}; ids look like remote:<server>:<model>, "
                         f"servers: {', '.join(servers) or 'none set (remote_servers in forge.json)'}")
    return servers[label], model


def request_body(model, messages, options=None, think=None):
    """Ollama-style options -> an OpenAI chat body."""
    options = options or {}
    body = {"model": model, "messages": messages, "stream": True, "stream_options": {"include_usage": True}}
    if options.get("num_predict"):
        body["max_tokens"] = int(options["num_predict"])
    for key in ("temperature", "top_p", "top_k", "seed"):
        if key in options:
            body[key] = options[key]
    if think is not None:
        # vLLM and llama.cpp both read the template switch from chat_template_kwargs
        body["chat_template_kwargs"] = {"enable_thinking": bool(think)}
    return body


async def chat(name, messages, options=None, think=None):
    """Yields {"delta"} and {"thinking"} pieces, then one {"done": stats}, like the other backends."""
    server, model = split(name)
    body = request_body(model, messages, options, think)
    started, first, usage = time.time(), None, {}
    async with httpx.AsyncClient(timeout=httpx.Timeout(600, connect=10)) as client:
        async with client.stream("POST", f"{_base(server)}/chat/completions", json=body,
                                 headers=_headers(server)) as r:
            if r.status_code != 200:
                raise RuntimeError(f"remote {r.status_code}: {(await r.aread()).decode()[:300]}")
            async for line in r.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                part = json.loads(data)
                if part.get("error"):
                    raise RuntimeError(str(part["error"])[:300])
                usage = part.get("usage") or usage
                for choice in part.get("choices", []):
                    delta = choice.get("delta") or {}
                    thinking = delta.get("reasoning_content") or delta.get("reasoning")
                    if thinking:
                        first = first or time.time()
                        yield {"thinking": thinking}
                    if delta.get("content"):
                        first = first or time.time()
                        yield {"delta": delta["content"]}
    ended = time.time()
    tokens = usage.get("completion_tokens", 0)
    gen = ended - first if first else 0
    yield {"done": {"tokens": tokens, "prompt_tokens": usage.get("prompt_tokens", 0),
                    "seconds": round(ended - started, 2), "load_seconds": 0,
                    "tokens_per_s": round((tokens - 1) / gen, 1) if gen > 0 and tokens > 1 else None}}
