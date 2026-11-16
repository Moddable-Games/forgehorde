"""The job queues: one heavy job at a time on this machine, and beside it one
light job at a time.

Tool runs and bench runs are jobs. A heavy job (a model of a few GB: bench,
evals, SDXL, Stable Audio, Whisper) waits for the heavy lane, so two model
jobs never compete for the 16 GB of memory (Stable Audio and an LMMS render
together nearly took the laptop down once). Light jobs (image checks, small
models under about 1 GB; a tool's `"heavy": false`) take their own lane, so a
quick check never waits an hour behind a bench. Chat streams
are not jobs: they talk to Ollama or MLX directly, and Ollama keeps its own
queue.

Each job is a JSON file in data/jobs/<id>.json; its files go to
data/outputs/<id>/.
"""
import asyncio
import json
import os
import re
import subprocess
import time
import traceback
import uuid
from pathlib import Path

from . import events, memory
from .config import DATA

JOBS = DATA / "jobs"
OUTPUTS = DATA / "outputs"
_queues: dict[str, asyncio.Queue] = {}   # "heavy" and "light"
_runners = {}   # kind -> async function(job, outdir) returning a result dict
_stoppers = {}  # running job id -> function that stops its work (set by the runner)
_cancelled = {}  # job id -> who cancelled it


# While any job runs, the Mac must not idle-sleep: sleep pauses every process,
# and a model call frozen mid-answer can time out after the wake (a bench ran
# 39 minutes for one model across a sleep on 2026-11-12). caffeinate -i holds
# an idle-sleep assertion; -w ties it to this server, so it can never outlive
# ForgeHorde. The display still sleeps; closing the lid still sleeps the Mac.
_awake = {"busy": 0, "proc": None}


def _hold_awake(on):
    _awake["busy"] += 1 if on else -1
    proc = _awake["proc"]
    if _awake["busy"] > 0 and (proc is None or proc.poll() is not None):
        try:
            _awake["proc"] = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        except OSError:   # not on macOS: nothing to hold
            _awake["proc"] = None
    elif _awake["busy"] <= 0 and proc is not None:
        _awake["busy"] = 0
        proc.terminate()
        _awake["proc"] = None


def register(kind, runner):
    _runners[kind] = runner


def _write(job):
    (JOBS / f"{job['id']}.json").write_text(json.dumps(job, indent=1))


SAFE_PART = re.compile(r"[\w.-]+")


def output_path(job_id, name):
    """A job's output file by its name in result.files, which may sit in sub-folders
    (the art check writes fixed/BUILDINGS/<file>.png). Each part of the path must be a
    plain name (no "..", no hidden files) and the file must exist; else None."""
    parts = str(name).split("/")
    if not re.fullmatch(r"[0-9a-z-]+", str(job_id)) or not all(
            SAFE_PART.fullmatch(p) and not p.startswith(".") for p in parts):
        return None
    path = OUTPUTS / job_id / Path(*parts)
    return path if path.is_file() else None


def get(job_id):
    path = JOBS / f"{job_id}.json"
    return json.loads(path.read_text()) if path.exists() else None


def listing(limit=50):
    files = sorted(JOBS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    return [json.loads(p.read_text()) for p in files]


def submit(kind, params, who, heavy=True):
    if kind not in _runners:
        raise ValueError(f"unknown job kind {kind}")
    lane = "heavy" if heavy else "light"
    job = {"id": time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6], "kind": kind, "params": params,
           "who": who, "lane": lane, "status": "queued", "queued": time.time(), "started": None, "finished": None,
           "result": None, "error": None, "log": []}
    _write(job)
    _queues[lane].put_nowait(job["id"])
    events.record("info", kind, f"queued by {who}", job=job["id"])
    return job


def on_cancel(job_id, stop):
    """A runner says how to stop its running job (tools: stop the engine's process group)."""
    _stoppers[job_id] = stop


def cancel(job_id, who):
    """Cancel a queued job (it is skipped when its turn comes) or a running one (its work is
    stopped; the job ends as cancelled, not failed). Returns the job, or None if it was not
    queued or running."""
    job = get(job_id)
    if not job or job["status"] not in ("queued", "running"):
        return None
    _cancelled[job_id] = who
    if job["status"] == "queued":
        job["status"], job["error"], job["finished"] = "cancelled", f"cancelled by {who}", time.time()
        _write(job)
    elif stop := _stoppers.get(job_id):
        stop()
    events.record("info", job["kind"], f"cancelled by {who}", job=job_id)
    return job


def log(job, line):
    job["log"].append(line)
    _write(job)


async def worker(queue):
    while True:
        job_id = await queue.get()
        job = get(job_id)
        if not job or job["status"] != "queued":   # cancelled while it waited
            continue
        job["status"], job["started"] = "running", time.time()
        _write(job)
        outdir = OUTPUTS / job_id
        outdir.mkdir(parents=True, exist_ok=True)
        events.record("info", job["kind"], "started", job=job_id)
        watch = memory.Watch()
        _hold_awake(True)
        try:
            job["result"] = await _runners[job["kind"]](job, outdir)
            job["status"] = "done"
        except Exception as e:   # a failed job must never stop the worker
            job["status"], job["error"] = "failed", str(e)
            job["trace"] = traceback.format_exc(limit=5)
        finally:
            _hold_awake(False)
            _stoppers.pop(job_id, None)
        if job_id in _cancelled:
            job["status"], job["error"] = "cancelled", f"cancelled by {_cancelled.pop(job_id)}"
        job["finished"] = time.time()
        job["memory"] = await watch.result()
        _write(job)
        took = f"{job['finished'] - job['started']:.1f} s"
        if job["status"] == "done":
            m = job["memory"]
            events.record("info", job["kind"], f"done in {took}; memory peak {m['peak_used_gb']} of {m['total_gb']} GB"
                          + (f", swap grew {m['swap_grew_gb']} GB" if m["swap_grew_gb"] else ""), job=job_id)
        elif job["status"] == "failed":
            events.record("error", job["kind"], f"failed after {took}: {job['error'][:200]}",
                          detail="\n".join(job["log"][-40:]) + "\n\n" + job.get("trace", ""), job=job_id)


def start():
    """Called once the event loop runs. Jobs left queued or running by a stop are marked failed."""
    for lane in ("heavy", "light"):
        _queues[lane] = asyncio.Queue()
    for job in listing(limit=10_000):
        if job["status"] in ("queued", "running"):
            job["status"], job["error"] = "failed", "ForgeHorde stopped before this job finished"
            _write(job)
    return [asyncio.create_task(worker(q)) for q in _queues.values()]
