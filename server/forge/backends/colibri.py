"""colibri backend: big mixture-of-experts models on a small machine.

colibri (github.com/JustVugg/colibri, Apache 2.0) keeps a model's experts on
disk and reads only the ones each token needs, so Qwen3.6-35B-A3B (22 GB)
answers on the 16 GB laptop in about 3 GB of memory, at about 2 tokens a
second on the CPU (trial 2026-11-13).

Its own server (`coli serve`) speaks the OpenAI chat API. ForgeHorde starts one
for the model asked for, under sandbox-exec (colibri.sb: no network beyond this
machine, writes only in the colibri folder), and stops it after a few idle
minutes or when another colibri model is wanted.

Layout of `colibri_dir` (settings): `src/` the engine checkout (built with
`make -C src/c qwen36`), `models/<name>/` each imported model (`coli import`).
"""
import asyncio
import atexit
import json
import os
import shutil
import signal
import socket
import time
from pathlib import Path

import httpx

from .. import children
from ..config import DATA, SETTINGS

NAME = "colibri"
HOME = Path(SETTINGS["colibri_dir"]).expanduser()
PROFILE = Path(__file__).with_name("colibri.sb")
KEEP_ALIVE = SETTINGS.get("colibri_keep_alive_s", 300)
STARTUP_S = 180
_server = {"name": None, "proc": None, "port": None, "timer": None, "log": None}
_lock = asyncio.Lock()


def _model_dirs():
    root = HOME / "models"
    return sorted(p.parent for p in root.glob("*/config.json")) if root.exists() else []


async def models():
    out = []
    for d in _model_dirs():
        try:
            link = json.loads((d / "gguf.json").read_text())
        except (OSError, ValueError):
            link = {}
        source = Path(link.get("gguf", d.name)).stem
        out.append({"id": f"{NAME}:{d.name}", "backend": NAME, "name": source, "params": None,
                    "size_gb": round(link.get("size", 0) / 1e9, 1) or None,
                    "quant": source.rsplit("-", 1)[-1] if "Q" in source else None,
                    "family": link.get("arch")})
    return out


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _stop():
    if _server["timer"]:
        _server["timer"].cancel()
    proc = _server["proc"]
    if proc and proc.returncode is None:
        try:   # the launcher and its engine process: its own session, so stop the whole group
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    if proc:
        children.untrack(proc.pid)
    if _server["log"]:
        _server["log"].close()
    _server.update(name=None, proc=None, port=None, timer=None, log=None)


atexit.register(_stop)   # never leave a 3 GB server behind when ForgeHorde stops


async def unload_model(name=None):
    """Backend interface: stop the server now (between bench or eval models)."""
    _stop()


def _touch():
    """Restart the idle countdown after each answer."""
    if _server["timer"]:
        _server["timer"].cancel()
    if KEEP_ALIVE > 0:
        _server["timer"] = asyncio.get_running_loop().call_later(KEEP_ALIVE, _stop)


async def _ensure(name):
    """The port of a running server for this model, starting one if needed."""
    async with _lock:
        proc = _server["proc"]
        if _server["name"] == name and proc and proc.returncode is None:
            return _server["port"]
        _stop()
        model = HOME / "models" / name
        if not (model / "config.json").exists():
            raise RuntimeError(f"no colibri model {name} in {HOME / 'models'}")
        python = SETTINGS.get("colibri_python") or shutil.which("python3", path="/opt/homebrew/bin:/usr/bin")
        port = _free_port()
        log = open(DATA / "colibri.log", "a")
        log.write(f"\n== {time.strftime('%Y-%m-%d %H:%M:%S')} start {name} on {port}\n")
        log.flush()
        proc = await asyncio.create_subprocess_exec(
            "sandbox-exec", "-f", str(PROFILE), "-D", f"COLI_DIR={HOME}", "-D", f"HOME={Path.home()}",
            python, str(HOME / "src" / "c" / "coli"), "serve", "--model", str(model),
            "--host", "127.0.0.1", "--port", str(port), "--model-id", name,
            "--ram", str(SETTINGS.get("colibri_ram_gb", 8)),
            stdout=log, stderr=asyncio.subprocess.STDOUT, start_new_session=True)
        children.track(proc.pid, f"colibri server {name}")   # swept at the next start if ForgeHorde is killed
        _server.update(name=name, proc=proc, port=port, log=log)
        deadline = time.time() + STARTUP_S
        async with httpx.AsyncClient(timeout=2) as client:
            while time.time() < deadline:
                if proc.returncode is not None:
                    _stop()
                    raise RuntimeError(f"colibri stopped while starting (exit {proc.returncode}); see data/colibri.log")
                try:
                    if (await client.get(f"http://127.0.0.1:{port}/health")).status_code == 200:
                        return port
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(0.5)
        _stop()
        raise RuntimeError(f"colibri did not answer within {STARTUP_S} s; see data/colibri.log")


async def chat(name, messages, options=None, think=None):
    """Yields {"delta": text} and {"thinking": text} pieces, then one {"done": stats},
    like the Ollama backend. Options use Ollama's names (num_predict, temperature)."""
    options = options or {}
    started = time.time()
    port = await _ensure(name)
    loaded = time.time()
    body = {"model": name, "messages": messages, "stream": True, "stream_options": {"include_usage": True}}
    if options.get("num_predict"):
        body["max_tokens"] = int(options["num_predict"])
    for key in ("temperature", "top_p", "top_k", "seed"):
        if key in options:
            body[key] = options[key]
    if think is not None:
        body["enable_thinking"] = bool(think)
    usage, first = {}, None
    try:
        # long reads: a long prompt is read at CPU speed before the first token
        async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=5)) as client:
            async with client.stream("POST", f"http://127.0.0.1:{port}/v1/chat/completions", json=body) as r:
                if r.status_code != 200:
                    raise RuntimeError(f"colibri {r.status_code}: {(await r.aread()).decode()[:300]}")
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
                        delta = choice.get("delta", {})
                        if delta.get("reasoning_content"):
                            first = first or time.time()
                            yield {"thinking": delta["reasoning_content"]}
                        if delta.get("content"):
                            first = first or time.time()
                            yield {"delta": delta["content"]}
    finally:
        _touch()
    ended = time.time()
    tokens = usage.get("completion_tokens", 0)
    # tokens after the first, over the time after the first: generation speed without the prompt
    gen = ended - first if first else 0
    yield {"done": {"tokens": tokens, "prompt_tokens": usage.get("prompt_tokens", 0),
                    "seconds": round(ended - started, 2), "load_seconds": round(loaded - started, 2),
                    "tokens_per_s": round((tokens - 1) / gen, 1) if gen > 0 and tokens > 1 else None}}
