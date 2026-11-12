"""MLX backend: models run inside Forge itself on Apple Silicon (mlx-lm).

Same chat as Ollama, so the two can be compared on speed and memory. MLX is
also the route to fine-tuning (LoRA adapters on our own data, roadmap), and a
model loaded with an adapter is just `load(repo, adapter_path=...)` here.

One MLX model is held in memory at a time; asking for another unloads it.
Generation runs on one dedicated thread (MLX streams are per thread) and is
handed to the event loop piece by piece.
"""
import asyncio
import gc
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..config import SETTINGS

NAME = "mlx"
_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlx")
_loaded = {"repo": None, "model": None, "tokenizer": None}
_busy = threading.Lock()


def _cached(repo):
    folder = Path.home() / ".cache" / "huggingface" / "hub" / ("models--" + repo.replace("/", "--"))
    return folder.exists()


async def models():
    return [{"id": f"mlx:{repo}", "backend": NAME, "name": repo.split("/")[-1], "repo": repo,
             "downloaded": _cached(repo), "params": None, "quant": "4bit" if "4bit" in repo else None}
            for repo in SETTINGS.get("mlx_models", [])]


def _ensure(repo):
    if _loaded["repo"] != repo:
        from mlx_lm import load
        _loaded.update(repo=None, model=None, tokenizer=None)
        gc.collect()
        model, tokenizer = load(repo)
        _loaded.update(repo=repo, model=model, tokenizer=tokenizer)
    return _loaded["model"], _loaded["tokenizer"]


def _generate(repo, messages, options, think, emit):
    from mlx_lm import stream_generate
    from mlx_lm.sample_utils import make_sampler
    with _busy:
        model, tokenizer = _ensure(repo)
        kwargs = {}
        if think is not None:
            kwargs["enable_thinking"] = bool(think)   # Qwen-style templates read this
        try:
            prompt = tokenizer.apply_chat_template(messages, add_generation_prompt=True, tokenize=False, **kwargs)
        except TypeError:
            prompt = tokenizer.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)
        sampler = make_sampler(temp=float(options.get("temperature", 0.7)), top_p=float(options.get("top_p", 0.95)))
        last = None
        for part in stream_generate(model, tokenizer, prompt, max_tokens=int(options.get("num_predict", 2048)),
                                    sampler=sampler):
            if part.text:
                emit({"delta": part.text})
            last = part
        emit({"done": {"tokens": last.generation_tokens if last else 0,
                       "prompt_tokens": last.prompt_tokens if last else 0,
                       "tokens_per_s": round(last.generation_tps, 1) if last else None,
                       "peak_memory_gb": round(last.peak_memory, 2) if last else None}})


async def chat(repo, messages, options=None, think=None):
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue()

    def emit(piece):
        loop.call_soon_threadsafe(queue.put_nowait, piece)

    def run():
        try:
            _generate(repo, messages, options or {}, think, emit)
        except Exception as e:
            emit({"error": str(e)})
        emit(None)

    loop.run_in_executor(_pool, run)
    while (piece := await queue.get()) is not None:
        if "error" in piece:
            raise RuntimeError(piece["error"])
        yield piece
