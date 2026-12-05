"""Model backends. A model id is "<backend>:<name>", e.g. "ollama:qwen3.5:9b"
or "mlx:mlx-community/Qwen3.5-4B-4bit" or "colibri:qwen36-q4km" or "remote:gpu-box:Qwen/Qwen3.5-27B"
(any OpenAI-style server: vLLM, llama.cpp, see remote.py). A new runtime is one module
with the same two functions: models() and chat()."""
from . import colibri, mlx, ollama, remote

BACKENDS = {ollama.NAME: ollama, mlx.NAME: mlx, colibri.NAME: colibri, remote.NAME: remote}


async def all_models():
    """Chat models only: embedding models (used by retrieval, not for talking to) are left out."""
    out = []
    for backend in BACKENDS.values():
        out += [m for m in await backend.models() if "embed" not in m["id"].lower()]
    return out


def split(model_id):
    backend, _, name = model_id.partition(":")
    if backend not in BACKENDS or not name:
        raise ValueError(f"unknown model {model_id}; ids look like ollama:<name>, mlx:<repo>, colibri:<model folder> or remote:<server>:<model>")
    return BACKENDS[backend], name


async def release(model_id):
    """Free a model's memory now (between bench models, so two never share the machine)."""
    backend, name = split(model_id)
    if hasattr(backend, "unload_model"):
        await backend.unload_model(name)
    elif hasattr(backend, "unload"):
        await backend.unload(name)


async def chat(model_id, messages, options=None, think=None):
    backend, name = split(model_id)
    async for piece in backend.chat(name, messages, options, think):
        yield piece


def absorb(answer, piece):
    """Add one streamed piece to an answer {"content", "thinking", "stats"}."""
    if "replace" in piece:
        answer.update(piece["replace"])
    answer["content"] += piece.get("delta", "")
    answer["thinking"] += piece.get("thinking", "")
    if "done" in piece:
        answer["stats"] = piece["done"]
    return answer
