"""MLX backend: models run inside ForgeHorde itself on Apple Silicon (mlx-lm).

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
_idle = {"timer": None}
KEEP_ALIVE = SETTINGS.get("mlx_keep_alive_s", 300)   # like Ollama: drop the model after 5 idle minutes


async def unload_model(repo=None):
    """Backend interface: release the held model now."""
    unload()


def unload():
    """Release the held model (runs on the MLX thread so it never races a generation)."""
    def drop():
        if _loaded["repo"]:
            _loaded.update(repo=None, model=None, tokenizer=None)
            gc.collect()
            try:
                import mlx.core as mx
                mx.clear_cache()
            except Exception:
                pass
    _pool.submit(drop)


def _touch():
    """Restart the idle countdown after each answer."""
    if _idle["timer"]:
        _idle["timer"].cancel()
    if KEEP_ALIVE > 0:
        _idle["timer"] = threading.Timer(KEEP_ALIVE, unload)
        _idle["timer"].daemon = True
        _idle["timer"].start()


async def models():
    return [{"id": f"mlx:{repo}", "backend": NAME, "name": repo.split("/")[-1], "repo": repo,
             "downloaded": _complete(repo), "params": None, "quant": "4bit" if "4bit" in repo else None}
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


class NotDownloaded(RuntimeError):
    """The model is not on disk yet: chat never starts a multi-GB download by itself."""


def folder_gb(repo):
    folder = Path.home() / ".cache" / "huggingface" / "hub" / ("models--" + repo.replace("/", "--"))
    if not folder.exists():
        return 0.0
    # huggingface_hub 2.x links blobs to a shared store: count each real file once
    real = {f.resolve() for f in folder.rglob("*") if f.is_file()}
    return round(sum(f.stat().st_size for f in real) / 1e9, 2)


def _complete(repo):
    """Downloaded in full: a snapshot with its config and every weight shard, and no partial files."""
    folder = Path.home() / ".cache" / "huggingface" / "hub" / ("models--" + repo.replace("/", "--"))
    snaps = list((folder / "snapshots").glob("*")) if (folder / "snapshots").exists() else []
    if not snaps or any(folder.glob("blobs/*.incomplete")):
        return False
    snap = snaps[0]
    if not (snap / "config.json").exists():
        return False
    index = snap / "model.safetensors.index.json"
    if index.exists():
        import json
        shards = set(json.loads(index.read_text())["weight_map"].values())
        return all((snap / s).exists() for s in shards)
    return any(snap.glob("*.safetensors"))


async def download(job, outdir):
    """Job runner: fetch an MLX repo into the Hugging Face cache, logging progress (resumes partial downloads)."""
    from huggingface_hub import snapshot_download
    from .. import jobs
    repo = job["params"]["repo"]
    files = job["params"].get("files") or None   # only these files (a big repo, one file needed)
    task = asyncio.get_running_loop().run_in_executor(None, lambda: snapshot_download(repo, allow_patterns=files))
    while not task.done():
        await asyncio.sleep(5)
        jobs.log(job, f"{folder_gb(repo)} GB on disk")
    await task
    return {"files": [], "data": {"repo": repo, "gb": folder_gb(repo)}}


async def chat(repo, messages, options=None, think=None):
    if not _complete(repo):
        raise NotDownloaded(f"{repo} is not downloaded yet ({folder_gb(repo)} GB on disk). "
                            "Download it first (it is several GB); chat will not start a download by itself.")
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue()

    def emit(piece):
        loop.call_soon_threadsafe(queue.put_nowait, piece)

    def run():
        try:
            _generate(repo, messages, options or {}, think, emit)
        except Exception as e:
            emit({"error": str(e)})
        _touch()
        emit(None)

    loop.run_in_executor(_pool, run)
    while (piece := await queue.get()) is not None:
        if "error" in piece:
            raise RuntimeError(piece["error"])
        yield piece
