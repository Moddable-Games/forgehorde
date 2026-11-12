"""Memory readout: what the machine has free now, which models are held, and
the peak while a job runs, so heavy jobs can be planned on a 16 GB laptop.

Apple Silicon has one pool of memory shared by CPU and GPU, so "GPU memory"
here is what each model runtime holds: Ollama's loaded models (/api/ps,
size_vram) and the MLX model in this process (mlx.core active memory).
"""
import asyncio
import time

import httpx
import psutil

from .config import SETTINGS

GB = 1e9


def _gb(n):
    return round(n / GB, 2)


def _ollama_procs():
    found = []
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            if p.info["name"] and p.info["name"].startswith("ollama") and p.info["memory_info"]:
                found.append(p.info["memory_info"].rss)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return sum(found)


def _forge_tree():
    me = psutil.Process()
    total = me.memory_info().rss
    for child in me.children(recursive=True):
        try:
            total += child.memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return total


def _mlx():
    from .backends import mlx
    held = mlx._loaded["repo"]
    try:
        import mlx.core as mx
        active = mx.get_active_memory()
    except Exception:
        active = 0
    return held, active


async def _ollama_loaded():
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            r = await client.get(f"{SETTINGS['ollama_url']}/api/ps")
            return [{"name": m["name"], "gb": _gb(m.get("size_vram") or m.get("size") or 0)}
                    for m in r.json().get("models", [])]
    except Exception:
        return []


def sample():
    """One quick reading (no network): system, swap, ForgeHorde and its tools, Ollama, MLX."""
    vm, swap = psutil.virtual_memory(), psutil.swap_memory()
    held, mlx_active = _mlx()
    return {"total": vm.total, "used": vm.total - vm.available, "available": vm.available,
            "swap": swap.used, "forge": _forge_tree(), "ollama": _ollama_procs(),
            "mlx": mlx_active, "mlx_model": held}


async def now():
    """The readout for /api/status and the header."""
    s = sample()
    return {"total_gb": _gb(s["total"]), "used_gb": _gb(s["used"]), "available_gb": _gb(s["available"]),
            "swap_gb": _gb(s["swap"]), "forge_gb": _gb(s["forge"]), "ollama_gb": _gb(s["ollama"]),
            "loaded": await _ollama_loaded() + ([{"name": f"mlx:{s['mlx_model']}", "gb": _gb(s["mlx"])}]
                                                if s["mlx_model"] else [])}


class Watch:
    """Samples every second while a job runs; .result() gives the start and peaks."""

    def __init__(self):
        self.start = sample()
        self.peak = dict(self.start)
        self.task = asyncio.create_task(self._run())

    async def _run(self):
        while True:
            await asyncio.sleep(1)
            s = await asyncio.to_thread(sample)
            for k in ("used", "swap", "forge", "ollama", "mlx"):
                self.peak[k] = max(self.peak[k], s[k])
            if s["mlx_model"]:
                self.peak["mlx_model"] = s["mlx_model"]

    async def result(self):
        self.task.cancel()
        loaded = await _ollama_loaded()
        start, peak = self.start, self.peak
        return {"start_used_gb": _gb(start["used"]), "peak_used_gb": _gb(peak["used"]),
                "total_gb": _gb(start["total"]),
                "peak_swap_gb": _gb(peak["swap"]), "swap_grew_gb": _gb(max(0, peak["swap"] - start["swap"])),
                "peak_forge_gb": _gb(peak["forge"]), "peak_ollama_gb": _gb(peak["ollama"]),
                "peak_mlx_gb": _gb(peak["mlx"]),
                "models": [m["name"] for m in loaded] + ([f"mlx:{peak['mlx_model']}"] if peak["mlx_model"] else []),
                "measured_at": time.time()}
