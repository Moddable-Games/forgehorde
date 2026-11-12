"""The heavy-job queue: one heavy job at a time on this machine.

Tool runs and bench runs are jobs. A job is queued, then run by a single
worker, so two model jobs never compete for the 16 GB of memory (Stable Audio
and an LMMS render together nearly took the laptop down once). Chat streams
are not jobs: they talk to Ollama or MLX directly, and Ollama keeps its own
queue.

Each job is a JSON file in data/jobs/<id>.json; its files go to
data/outputs/<id>/.
"""
import asyncio
import json
import time
import traceback
import uuid

from . import events, memory
from .config import DATA

JOBS = DATA / "jobs"
OUTPUTS = DATA / "outputs"
_queue: asyncio.Queue | None = None
_runners = {}   # kind -> async function(job, outdir) returning a result dict


def register(kind, runner):
    _runners[kind] = runner


def _write(job):
    (JOBS / f"{job['id']}.json").write_text(json.dumps(job, indent=1))


def get(job_id):
    path = JOBS / f"{job_id}.json"
    return json.loads(path.read_text()) if path.exists() else None


def listing(limit=50):
    files = sorted(JOBS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    return [json.loads(p.read_text()) for p in files]


def submit(kind, params, who):
    if kind not in _runners:
        raise ValueError(f"unknown job kind {kind}")
    job = {"id": time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6], "kind": kind, "params": params,
           "who": who, "status": "queued", "queued": time.time(), "started": None, "finished": None,
           "result": None, "error": None, "log": []}
    _write(job)
    _queue.put_nowait(job["id"])
    events.record("info", kind, f"queued by {who}", job=job["id"])
    return job


def log(job, line):
    job["log"].append(line)
    _write(job)


async def worker():
    while True:
        job_id = await _queue.get()
        job = get(job_id)
        if not job:
            continue
        job["status"], job["started"] = "running", time.time()
        _write(job)
        outdir = OUTPUTS / job_id
        outdir.mkdir(parents=True, exist_ok=True)
        events.record("info", job["kind"], "started", job=job_id)
        watch = memory.Watch()
        try:
            job["result"] = await _runners[job["kind"]](job, outdir)
            job["status"] = "done"
        except Exception as e:   # a failed job must never stop the worker
            job["status"], job["error"] = "failed", str(e)
            job["trace"] = traceback.format_exc(limit=5)
        job["finished"] = time.time()
        job["memory"] = await watch.result()
        _write(job)
        took = f"{job['finished'] - job['started']:.1f} s"
        if job["status"] == "done":
            m = job["memory"]
            events.record("info", job["kind"], f"done in {took}; memory peak {m['peak_used_gb']} of {m['total_gb']} GB"
                          + (f", swap grew {m['swap_grew_gb']} GB" if m["swap_grew_gb"] else ""), job=job_id)
        else:
            events.record("error", job["kind"], f"failed after {took}: {job['error'][:200]}",
                          detail="\n".join(job["log"][-40:]) + "\n\n" + job.get("trace", ""), job=job_id)


def start():
    """Called once the event loop runs. Jobs left queued or running by a stop are marked failed."""
    global _queue
    _queue = asyncio.Queue()
    for job in listing(limit=10_000):
        if job["status"] in ("queued", "running"):
            job["status"], job["error"] = "failed", "ForgeHorde stopped before this job finished"
            _write(job)
    return asyncio.create_task(worker())
