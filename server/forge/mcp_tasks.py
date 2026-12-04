"""Tasks over MCP (extension io.modelcontextprotocol/tasks, SEP-2663, schema v2).

Every ForgeHorde tool run is already a durable job on disk, so a task is a
job: the task id is the job id. When a client declares the tasks extension in
a request's capabilities, a job-starting tool call (run_tool, run_bench)
returns a CreateTaskResult instead of the job, and the client collects the
outcome with tasks/get. Clients without the extension get the job as before
and poll get_job.

States: queued and running are "working" (with the queue position or the
latest log line as the message); done is "completed" with the CallToolResult a
blocking call would have given; a failed job is "completed" with isError, as
a failed tool call is; cancelled is "cancelled".
"""
import json
import time
from datetime import datetime, timezone

from mcp_types import RequestParams

from mcp.server.extension import Extension, MethodBinding
from mcp.shared.exceptions import MCPError

from . import jobs
from .auth import current

EXTENSION_ID = "io.modelcontextprotocol/tasks"
TASK_TOOLS = {"run_tool", "run_bench", "execute"}
INVALID_PARAMS = -32602
POLL_MS = {"heavy": 30_000, "light": 5_000, "script": 15_000}


def _iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z") if t else None


def client_wants_tasks(ctx) -> bool:
    caps = getattr(ctx.session, "client_capabilities", None)
    return bool(caps and caps.extensions and EXTENSION_ID in caps.extensions)


def _job_or_error(task_id):
    job = jobs.get(task_id)
    if not job:
        raise MCPError(INVALID_PARAMS, f"unknown task: {task_id}")
    return job


def _need(scope):
    c = current.get()
    if not c or scope not in c.scopes:
        raise MCPError(INVALID_PARAMS, f"this key lacks the '{scope}' scope")


def _outcome(job) -> dict:
    """What a blocking tools/call would have returned once the job finished."""
    summary = {"job": job["id"], "kind": job["kind"], "status": job["status"],
               "took_s": round(job["finished"] - job["started"], 1) if job.get("finished") and job.get("started") else None,
               "result": job.get("result"), "error": job.get("error")}
    return {"content": [{"type": "text", "text": json.dumps(summary, indent=1)}],
            "structuredContent": summary, "isError": job["status"] == "failed"}


def _message(job) -> str | None:
    if job["status"] == "queued":
        lane = jobs.queue().get(job["lane"], {})
        line = lane.get("waiting", [])
        ids = [j.get("id") for j in line]
        if job["id"] not in ids:
            return f"waiting in the {job['lane']} queue"
        mine = line[ids.index(job["id"])]
        msg = f"waiting in the {job['lane']} queue, position {ids.index(job['id']) + 1} of {len(ids)}"
        if lane.get("paused"):
            return msg + "; the lane is paused"
        return msg + (f", starts in about {round(mine['starts_in_s'] / 60)} min" if mine.get("starts_in_s") else "")
    if job["status"] == "running":
        log = [l for l in job.get("log") or [] if l.strip()]
        return log[-1][:200] if log else "running"
    if job["status"] == "cancelled":
        return job.get("error") or "cancelled"
    if job["status"] == "failed":
        return (job.get("error") or "failed")[:200]
    return None


def _safe_message(job) -> str | None:
    try:
        return _message(job)
    except Exception:   # a status line must never break tasks/get
        return None


def task_of(job) -> dict:
    status = {"queued": "working", "running": "working", "done": "completed",
              "failed": "completed", "cancelled": "cancelled"}[job["status"]]
    path = jobs.JOBS / f"{job['id']}.json"
    task = {"taskId": job["id"], "status": status, "createdAt": _iso(job["queued"]),
            "lastUpdatedAt": _iso(path.stat().st_mtime if path.exists() else time.time()),
            "ttlMs": None, "pollIntervalMs": POLL_MS.get(job.get("lane"), 10_000)}
    msg = _safe_message(job)
    if msg:
        task["statusMessage"] = msg
    if status == "completed":
        task["result"] = _outcome(job)
    return task


class TaskParams(RequestParams):
    taskId: str


class TaskUpdateParams(RequestParams):
    taskId: str
    inputResponses: dict = {}


async def _get(ctx, params: TaskParams) -> dict:
    _need("read-outputs")
    return {"resultType": "complete", **task_of(_job_or_error(params.taskId))}


async def _update(ctx, params: TaskUpdateParams) -> dict:
    _job_or_error(params.taskId)   # no ForgeHorde job asks for input yet; responses are ignored, as the spec allows
    return {"resultType": "complete"}


async def _cancel(ctx, params: TaskParams) -> dict:
    _need("run-tools")
    job = _job_or_error(params.taskId)
    if job["status"] in ("queued", "running"):
        jobs.cancel(job["id"], current.get().name)   # cooperative: a running job stops at its next check
    return {"resultType": "complete"}


def _job_id(result) -> str | None:
    """The job a job-starting tool returned, from its structured or text content."""
    data = getattr(result, "structured_content", None)
    if isinstance(data, dict) and isinstance(data.get("result"), dict):
        data = data["result"]
    if not isinstance(data, dict):
        for block in getattr(result, "content", None) or []:
            try:
                data = json.loads(getattr(block, "text", ""))
                break
            except ValueError:
                continue
    return data.get("id") if isinstance(data, dict) and jobs.get(data.get("id", "")) else None


class Tasks(Extension):
    identifier = EXTENSION_ID

    def methods(self):
        return (MethodBinding("tasks/get", TaskParams, _get),
                MethodBinding("tasks/update", TaskUpdateParams, _update),
                MethodBinding("tasks/cancel", TaskParams, _cancel))

    async def intercept_tool_call(self, params, ctx, call_next):
        result = await call_next(ctx)
        if params.name not in TASK_TOOLS or not client_wants_tasks(ctx) or getattr(result, "is_error", False):
            return result
        job_id = _job_id(result)
        if not job_id:
            return result
        task = task_of(jobs.get(job_id))
        task.pop("result", None)
        return {"resultType": "task", **task}
