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

Queue control: each lane takes its next job by priority ("urgent", "normal", "overnight":
overnight jobs run only inside the overnight window (settings `overnight_window`, default
23:00-07:00, local time; null = whenever nothing else waits) and only when nothing else
waits; when the window closes, a morning summary of what ran and what failed goes to the
event log and data/overnight-summary.json), then by its place in the line ("order",
changed by move()). A lane can be paused: the running job finishes, nothing new starts;
a pause holds across restarts.
The queue survives a restart: queued jobs stay queued, and a job that was running goes
back to the front to run again (once; a second interruption fails it). Before a heavy job
starts, idle Ollama models are unloaded so two big models never share the memory.
"""
import asyncio
import json
import statistics
import os
import re
import subprocess
import threading
import time
import traceback
import uuid
from pathlib import Path

import httpx

from . import events, memory
from .config import DATA, SETTINGS

JOBS = DATA / "jobs"
OUTPUTS = DATA / "outputs"
LANES = ("heavy", "light", "script")   # script: Code Mode scripts, which wait on jobs in the other lanes
PRIORITIES = {"urgent": 0, "normal": 1, "overnight": 2}
OWN_OLLAMA = ("bench", "eval", "embed-index", "download")   # job kinds that use Ollama themselves
_waiting: dict[str, set] = {lane: set() for lane in LANES}  # queued job ids per lane
_wake: dict[str, asyncio.Event] = {}
PAUSED = DATA / "queue-paused.json"   # paused lanes, kept across restarts
SUMMARY = DATA / "overnight-summary.json"   # the last morning summary
_paused = {lane: False for lane in LANES}
_running: dict[str, str | None] = {lane: None for lane in LANES}
_start_lock = threading.Lock()   # an edit and the worker starting that job never cross
_runners = {}   # kind -> async function(job, outdir) returning a result dict
_stoppers = {}  # running job id -> function that stops its work (set by the runner)
_cancelled = {}  # job id -> who cancelled it
_enders = []     # called with every job that ends (recipes move on to their next step)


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


def on_end(fn):
    """fn(job) runs after each job ends: done, failed or cancelled."""
    _enders.append(fn)


def _ended(job):
    for fn in _enders:
        try:
            fn(job)
        except Exception as e:   # a listener must never stop the queue
            events.record("error", job["kind"], f"after the job ended: {e}", detail=traceback.format_exc(limit=5), job=job["id"])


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


def _signal(lane):
    if lane in _wake:
        _wake[lane].set()


NO_RERUN = {"code-mode"}   # a script may already have queued its jobs: never run it twice


def submit(kind, params, who, heavy=True, priority="normal", lane=None):
    if kind not in _runners:
        raise ValueError(f"unknown job kind {kind}")
    if priority not in PRIORITIES:
        raise ValueError(f"priority is one of {', '.join(PRIORITIES)}")
    lane = lane or ("heavy" if heavy else "light")
    now = time.time()
    job = {"id": time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6], "kind": kind, "params": params,
           "who": who, "lane": lane, "status": "queued", "queued": now, "started": None, "finished": None,
           "result": None, "error": None, "log": [], "priority": priority, "order": now}
    _write(job)
    _waiting[lane].add(job["id"])
    _signal(lane)
    events.record("info", kind, f"queued by {who}" + (f" ({priority})" if priority != "normal" else ""), job=job["id"])
    return job


def _line(lane):
    """The lane's queued jobs in the order they will run."""
    jobs = [j for j in (get(i) for i in list(_waiting[lane])) if j and j["status"] == "queued"]
    _waiting[lane] = {j["id"] for j in jobs}
    return sorted(jobs, key=lambda j: (PRIORITIES.get(j.get("priority", "normal"), 1), j.get("order", j["queued"])))


# --- The overnight window -------------------------------------------------

def window():
    """(start, end) as minutes after midnight, or None when overnight jobs may run at any time."""
    text = SETTINGS.get("overnight_window", "23:00-07:00")
    if not text:
        return None
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*", str(text))
    if not m:
        raise ValueError(f"overnight_window must look like 23:00-07:00, not {text!r}")
    h1, m1, h2, m2 = map(int, m.groups())
    return h1 * 60 + m1, h2 * 60 + m2


def window_open(now=None):
    w = window()
    if not w:
        return True
    t = time.localtime(now if now is not None else time.time())
    minute = t.tm_hour * 60 + t.tm_min
    start, end = w
    return start <= minute < end if start < end else (minute >= start or minute < end)


def _last_window(now=None):
    """(opened, closed) epoch seconds of the most recent window that has closed by now."""
    start, end = window()
    now = now if now is not None else time.time()
    t = time.localtime(now)
    midnight = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
    closed = midnight + end * 60
    if closed > now:
        closed -= 86400
    opened = closed - ((end - start) % 1440 or 1440) * 60
    return opened, closed


def _runnable(job):
    return job.get("priority") != "overnight" or window_open()


def overnight_summary(opened, closed):
    """What ran in one window: overnight jobs that finished in it, and those still waiting."""
    ran, waiting = [], []
    for j in listing(limit=2000):
        if j.get("priority") != "overnight":
            continue
        if j["status"] == "queued":
            waiting.append(_summary(j))
        elif j.get("finished") and opened <= j["finished"] <= closed + 60:
            ran.append(_summary(j) | {"finished": j["finished"], "error": (j.get("error") or "")[:300] or None,
                                      "took_s": round(j["finished"] - j["started"]) if j.get("started") else None})
    counts = {s: sum(1 for j in ran if j["status"] == s) for s in ("done", "failed", "cancelled")}
    return {"opened": opened, "closed": closed, "ran": ran, "waiting": waiting, "counts": counts}


def _morning_summary(now=None):
    """Write the summary of the last closed window once (also after a restart that missed it)."""
    if not window():
        return None
    opened, closed = _last_window(now)
    if SUMMARY.exists() and json.loads(SUMMARY.read_text()).get("closed") == closed:
        return None
    summary = overnight_summary(opened, closed)
    SUMMARY.write_text(json.dumps(summary, indent=1))
    c = summary["counts"]
    if summary["ran"] or summary["waiting"]:
        lines = [f"{j['status']}: {j.get('label') or j.get('tool') or j['kind']} ({j['id']})"
                 + (f": {j['error']}" if j.get("error") else "") for j in summary["ran"]]
        lines += [f"still waiting: {j.get('label') or j.get('tool') or j['kind']} ({j['id']})" for j in summary["waiting"]]
        events.record("error" if c["failed"] else "info", "overnight",
                      f"overnight: {c['done']} done, {c['failed']} failed, {c['cancelled']} cancelled, "
                      f"{len(summary['waiting'])} still waiting", detail="\n".join(lines))
    return summary


def overnight():
    """The window, whether it is open now, and the last morning summary (for the Jobs page)."""
    w = window()
    fmt = lambda m: f"{m // 60:02d}:{m % 60:02d}"
    last = json.loads(SUMMARY.read_text()) if SUMMARY.exists() else None
    return {"window": f"{fmt(w[0])}-{fmt(w[1])}" if w else None, "open": window_open(),
            "waiting": sum(1 for lane in LANES for j in _line(lane) if j.get("priority") == "overnight"),
            "last": last}


async def _overnight_watch():
    """Once a minute: write the morning summary when a window closes, and wake the lanes when
    one opens (overnight jobs held until then start without anything else being queued)."""
    was = window_open()
    while True:
        await asyncio.sleep(60)
        try:
            now = window_open()
            if now and not was:
                for lane in LANES:
                    _signal(lane)
            if was and not now:
                _morning_summary()
            was = now
        except Exception as e:   # a bad setting must never stop the queue
            events.record("error", "overnight", f"overnight window: {e}")


def set_priority(job_id, priority, who):
    job = get(job_id)
    if not job or job["status"] != "queued" or priority not in PRIORITIES:
        return None
    job["priority"] = priority
    _write(job)
    events.record("info", job["kind"], f"priority {priority} by {who}", job=job_id)
    return job


def move(job_id, where, who):
    """Move a queued job within its priority: "top", "bottom", "up" or "down"."""
    job = get(job_id)
    if not job or job["status"] != "queued" or where not in ("top", "bottom", "up", "down"):
        return None
    same = [j for j in _line(job["lane"]) if j.get("priority", "normal") == job.get("priority", "normal")]
    ids = [j["id"] for j in same]
    i = ids.index(job_id)
    orders = [j.get("order", j["queued"]) for j in same]
    if where == "top":
        job["order"] = orders[0] - 1
    elif where == "bottom":
        job["order"] = orders[-1] + 1
    elif where == "up" and i > 0:
        job["order"] = (orders[i - 2] + orders[i - 1]) / 2 if i > 1 else orders[0] - 1
    elif where == "down" and i < len(ids) - 1:
        job["order"] = (orders[i + 1] + orders[i + 2]) / 2 if i < len(ids) - 2 else orders[-1] + 1
    _write(job)
    return job


def edit(job_id, params, who):
    """Replace a queued job's params (its inputs, collection, label) before it starts; it keeps
    its place, lane and priority. None when it is no longer waiting (started, done, cancelled)."""
    with _start_lock:
        job = get(job_id)
        if not job or job["status"] != "queued" or _running.get(job.get("lane", "heavy")) == job_id:
            return None
        job["params"] = params
        job.setdefault("edits", []).append({"by": who, "at": time.time()})
        _write(job)
    events.record("info", job["kind"], f"edited by {who} while queued", job=job_id)
    return job


def pause(lane, paused, who):
    if lane not in LANES:
        raise ValueError(f"lane is one of {', '.join(LANES)}")
    _paused[lane] = bool(paused)
    PAUSED.write_text(json.dumps(_paused))
    events.record("info", "queue", f"{lane} lane {'paused' if paused else 'resumed'} by {who}")
    _signal(lane)
    return queue()


def cancel_many(who, collection=None, label=None):
    """Cancel every queued job in a collection, or whose label starts with label."""
    if not collection and not label:
        raise ValueError("give a collection or a label")
    done = []
    for lane in LANES:
        for j in _line(lane):
            p = j.get("params") or {}
            if (collection and p.get("collection") == collection) or (label and str(p.get("label", "")).startswith(label)):
                cancel(j["id"], who)
                done.append(j["id"])
    return done


def _durations():
    """Typical seconds per job, by what it runs (tool and model), from recent finished jobs."""
    seen = {}
    for j in listing(limit=600):
        if j["status"] == "done" and j.get("started") and j.get("finished"):
            seen.setdefault(_what(j), []).append(j["finished"] - j["started"])
    return {k: statistics.median(v) for k, v in seen.items()}


def _what(job):
    p = job.get("params") or {}
    model = (p.get("inputs") or {}).get("model")
    if isinstance(model, list):   # ticked models (Redraw): one run of them all
        model = " + ".join(map(str, model))
    return (job["kind"], p.get("tool"), model)


def _summary(j):
    p = j.get("params") or {}
    return {"id": j["id"], "kind": j["kind"], "tool": p.get("tool"), "label": p.get("label"), "collection": p.get("collection"),
            "who": j.get("who"), "priority": j.get("priority", "normal"), "status": j["status"], "queued": j["queued"],
            "started": j.get("started")}


def queue():
    """Each lane: paused or not, the running job, the waiting line with estimated start and run times."""
    typical = _durations()
    out = {}
    for lane in LANES:
        running = get(_running[lane]) if _running[lane] else None
        clock = 0.0
        if running:
            left = typical.get(_what(running))
            ran = time.time() - running["started"] if running.get("started") else 0.0   # just picked, not started yet
            clock = max(0.0, left - ran) if left else 0.0
        line = []
        held = not window_open()
        for j in _line(lane):
            took = typical.get(_what(j))
            if held and j.get("priority") == "overnight":   # waits for the window, not for the line
                line.append(_summary(j) | {"starts_in_s": None, "takes_s": round(took) if took else None, "held": True})
                continue
            line.append(_summary(j) | {"starts_in_s": round(clock), "takes_s": round(took) if took else None})
            clock += took or 0
        out[lane] = {"paused": _paused[lane], "running": _summary(running) if running else None,
                     "waiting": line, "total_s": round(clock)}
    return out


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
    if job["status"] == "cancelled":   # a running one ends in its worker
        _ended(job)
    return job


def log(job, line):
    job["log"].append(line)
    _write(job)


def _free_memory_for(job):
    """Before a heavy job: unload Ollama models nobody is using, so two big models never share memory."""
    if job["lane"] != "heavy" or job["kind"] in OWN_OLLAMA:
        return
    try:
        url = SETTINGS["ollama_url"]
        for m in httpx.get(f"{url}/api/ps", timeout=3).json().get("models", []):
            httpx.post(f"{url}/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=30)
            log(job, f"unloaded {m['name']} from Ollama to free memory")
    except (httpx.HTTPError, ValueError, KeyError):
        pass   # Ollama not running: nothing to free


async def worker(lane):
    while True:
        _wake[lane].clear()   # before looking, so a job queued meanwhile is never missed
        line = [] if _paused[lane] else [j for j in _line(lane) if _runnable(j)]
        if not line:
            await _wake[lane].wait()
            continue
        job_id = line[0]["id"]
        _waiting[lane].discard(job_id)
        _running[lane] = job_id
        await asyncio.to_thread(_free_memory_for, line[0])
        with _start_lock:   # an edit saved up to here runs as edited
            job = get(job_id)
            if job and job["status"] == "queued":
                job["status"], job["started"] = "running", time.time()
                _write(job)
        if not job or job["status"] != "running":   # cancelled while memory was freed
            _running[lane] = None
            continue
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
        _running[lane] = None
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
        await asyncio.to_thread(_ended, job)


def start():
    """Called once the event loop runs. Queued jobs stay queued; a job that was running goes
    back to the front of its line to run again, once (a second interruption fails it)."""
    for lane in LANES:
        _wake[lane] = asyncio.Event()
    if PAUSED.exists():   # a lane paused before a restart stays paused
        _paused.update({k: bool(v) for k, v in json.loads(PAUSED.read_text()).items() if k in LANES})
    for job in listing(limit=10_000):
        if job["status"] == "running":
            job["restarts"] = job.get("restarts", 0) + 1
            if job["kind"] in NO_RERUN:
                job["status"], job["error"] = "failed", "ForgeHorde restarted while this script ran; scripts are not run twice"
            elif job["restarts"] > 1:
                job["status"], job["error"] = "failed", "ForgeHorde stopped twice while this job ran"
            else:
                job["status"], job["started"] = "queued", None
                job["order"] = job.get("order", job["queued"]) - 1e9   # first in its line
                job["log"].append("ForgeHorde restarted while this ran: it runs again from the start")
            _write(job)
        if job["status"] == "queued":
            _waiting[job.get("lane", "heavy")].add(job["id"])
    for lane in LANES:
        _wake[lane].set()
    try:
        _morning_summary()   # a window that closed while ForgeHorde was stopped
    except Exception as e:
        events.record("error", "overnight", f"overnight window: {e}")
    return [asyncio.create_task(worker(lane)) for lane in LANES] + [asyncio.create_task(_overnight_watch())]
