"""Code Mode: an agent sends one script instead of many tool calls.

Two MCP tools, after Cloudflare's Code Mode and Anthropic's "code execution with MCP":

- search(code): JavaScript run against `catalog` (every tool with its inputs, every MCP
  function, every skill); returns whatever the script returns, so only the matching part of
  the catalogue reaches the agent.
- execute(code): JavaScript with a `forge` client (run a tool and wait, start several, read a
  result, call any other ForgeHorde MCP tool). Files pass between steps as job:<id>/<name>
  references and stay on this machine; only the script's return value and console lines go
  back to the agent.

Scripts run in QuickJS compiled to WebAssembly (tools/code-mode/run.mjs) in a Node process
started with Node's permission model: no network, files or processes inside the script. The
script's only way out is a request on stdout, answered here as the agent who sent it, with
its key's scopes and an audit line per call. execute runs as a job in the script lane, so a
script that waits an hour on a faceset is durable, visible in the queue and collectable as
an MCP task; it is never run twice.
"""
import asyncio
import json
import shutil
import time
from pathlib import Path

from . import jobs, tools
from .auth import Caller, current

ROOT = Path(__file__).resolve().parents[2]
RUNNER_DIR = ROOT / "tools" / "code-mode"
RUNNER = RUNNER_DIR / "run.mjs"
CPU_MS = 10_000           # per stretch of script code; waiting on a job costs nothing
MEMORY_MB = 64
SEARCH_WALL_S = 30
MAX_LOG_LINES = 200
MAX_RETURN_CHARS = 60_000
FINISHED = ("done", "failed", "cancelled")
NOT_FROM_SCRIPTS = {"execute", "search"}   # no scripts inside scripts

API = """forge.tools()                                  -> every tool: id, name, summary, heavy, inputs
forge.run(tool, inputs, {collection, label, priority}) -> starts a job, waits, returns {job, status, result, error}
forge.start(tool, inputs, {collection, label, priority}) -> starts a job, returns its id at once
forge.wait(jobId)                              -> waits for a job, returns {job, status, result, error}
forge.file(jobId, name)                        -> "job:<id>/<name>", to pass a result file to the next tool
forge.output(jobId, name)                      -> a text file's text, or {path, url} for a picture, sound or video
forge.call(name, args)                         -> any other ForgeHorde MCP tool (list_cast, add_to_cast, chat, ...)
console.log(...)                               -> lines returned with the result
Every forge function returns a promise: use await. `return` a value to send it back."""


# ---- the catalogue that search scripts filter ------------------------------------------

def catalog(server) -> dict:
    out = {"tools": [], "functions": [], "skills": []}
    for t in tools.listing():
        out["tools"].append({k: t.get(k) for k in ("id", "name", "group", "category", "summary", "heavy",
                                                   "inputs", "outputs", "model_name", "licence") if t.get(k) is not None})
    for t in server._tool_manager.list_tools():
        if t.name not in NOT_FROM_SCRIPTS:
            out["functions"].append({"name": t.name, "description": t.description,
                                     "parameters": t.parameters.get("properties", {})})
    from . import mcp_skills
    out["skills"] = [{"name": s.name, "description": s.frontmatter["description"], "uri": s.uri()}
                     for s in mcp_skills.SKILLS.values()]
    return out


# ---- answering the script's calls --------------------------------------------------------

def _need(caller, scope):
    if scope not in caller.scopes:
        raise PermissionError(f"this key lacks the '{scope}' scope")


def _summary(job):
    return {"job": job["id"], "status": job["status"], "result": job.get("result"), "error": job.get("error")}


async def _wait(job_id, script_job=None):
    seen = None
    while True:
        job = jobs.get(job_id)
        if not job:
            raise ValueError(f"no such job: {job_id}")
        if job["status"] in FINISHED:
            return _summary(job)
        if script_job and job["status"] != seen:
            seen = job["status"]
            jobs.log(script_job, f"waiting on {job_id} ({seen})")
        await asyncio.sleep(3 if job.get("lane") == "light" else 10)


async def _answer(server, caller, fn, args, children, script_job):
    if fn == "tools":
        _need(caller, "run-tools")
        return [{k: t.get(k) for k in ("id", "name", "summary", "heavy", "inputs", "people")} for t in tools.listing()]
    if fn in ("start", "run"):
        _need(caller, "run-tools")
        opts = {k: args.get(k) for k in ("collection", "label", "priority", "person")}
        if script_job and not opts["collection"]:
            opts["collection"] = (script_job["params"].get("collection"))
        job = tools.submit(args["tool"], args.get("inputs") or {}, caller.name, opts["collection"] or None,
                           opts["label"] or None, opts["priority"] or "normal", opts["person"] or None)
        children.append(job["id"])
        if script_job:
            jobs.log(script_job, f"started {args['tool']} as {job['id']}")
            script_job["params"]["children"] = children
        return job["id"] if fn == "start" else await _wait(job["id"], script_job)
    if fn == "wait":
        _need(caller, "read-outputs")
        return await _wait(args["job"], script_job)
    if fn == "output":
        fn, args = "call", {"name": "read_output", "args": {"job_id": args["job"], "name": args["name"]}}
    if fn == "call":
        name = args.get("name", "")
        if name in NOT_FROM_SCRIPTS:
            raise ValueError(f"{name} cannot be called from a script")
        result = await server.call_tool(name, args.get("args") or {})
        if getattr(result, "is_error", False):
            raise ValueError(" ".join(getattr(b, "text", "") for b in result.content)[:500])
        data = getattr(result, "structured_content", None)
        if isinstance(data, dict) and set(data) == {"result"}:
            data = data["result"]
        if data is None:
            texts = [getattr(b, "text", "") for b in result.content]
            try:
                data = json.loads(texts[0]) if len(texts) == 1 else texts
            except ValueError:
                data = texts[0] if len(texts) == 1 else texts
        return data
    raise ValueError(f"unknown forge function {fn}")


# ---- running one script ------------------------------------------------------------------

async def run_script(server, caller, mode, code, script_job=None, wall_s=None):
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Code Mode needs Node.js (node was not found on PATH)")
    if not (RUNNER_DIR / "node_modules").is_dir():
        raise RuntimeError("Code Mode's sandbox is not installed: run npm install in tools/code-mode")
    proc = await asyncio.create_subprocess_exec(
        node, "--permission", f"--allow-fs-read={RUNNER_DIR}", str(RUNNER),
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        cwd=str(RUNNER_DIR), env={"PATH": "/usr/bin:/bin"}, limit=16 * 1024 * 1024)
    if script_job:
        jobs.on_cancel(script_job["id"], proc.kill)
    init = {"mode": mode, "code": code, "cpu_ms": CPU_MS, "memory_mb": MEMORY_MB}
    if mode == "search":
        init["catalog"] = catalog(server)
    proc.stdin.write((json.dumps(init) + "\n").encode())
    await proc.stdin.drain()
    current.set(caller)   # calls from the script are made as this agent
    logs, children, outcome = [], [], None
    pending = set()

    async def reply(call):
        try:
            value = await _answer(server, caller, call["fn"], call.get("args") or {}, children, script_job)
            msg = {"id": call["id"], "ok": True, "value": value}
        except Exception as e:
            msg = {"id": call["id"], "ok": False, "error": str(e) or type(e).__name__}
        if proc.returncode is None:
            proc.stdin.write((json.dumps(msg, default=str) + "\n").encode())
            await proc.stdin.drain()

    async def read():
        nonlocal outcome
        async for raw in proc.stdout:
            msg = json.loads(raw)
            if msg["t"] == "log":
                if len(logs) < MAX_LOG_LINES:
                    logs.append(msg["line"])
                if script_job:
                    jobs.log(script_job, "console: " + msg["line"][:300])
            elif msg["t"] == "call":
                task = asyncio.create_task(reply(msg))
                pending.add(task)
                task.add_done_callback(pending.discard)
            else:
                outcome = msg

    try:
        await asyncio.wait_for(read(), timeout=wall_s)
    except asyncio.TimeoutError:
        proc.kill()
        outcome = {"t": "error", "message": f"the script ran past its {wall_s} s limit"}
    finally:
        for task in pending:
            task.cancel()
        if proc.returncode is None:
            proc.kill()
        await proc.wait()
    if outcome is None:
        err = (await proc.stderr.read()).decode()[-500:]
        outcome = {"t": "error", "message": "the sandbox stopped" + (f": {err}" if err else "")}
    result = {"ok": outcome["t"] == "done", "value": outcome.get("value"), "error": outcome.get("message"),
              "logs": logs, "jobs": children}
    if len(json.dumps(result, default=str)) > MAX_RETURN_CHARS:
        result["value"] = "(the return value was over 60,000 characters: return less, such as a summary or ids)"
    return result


# ---- execute as a job in the script lane -------------------------------------------------

_server = None


async def _run_job(job, outdir):
    p = job["params"]
    caller = Caller(job["who"], set(p.get("scopes") or []), "mcp")
    result = await run_script(_server, caller, "execute", p["code"], script_job=job)
    (outdir / "script.js").write_text(p["code"])
    (outdir / "result.json").write_text(json.dumps(result, indent=1, default=str))
    if job["id"] in jobs._cancelled:
        for child in result["jobs"]:   # a cancelled script takes its waiting jobs with it
            jobs.cancel(child, f"{job['who']} (script cancelled)")
    if not result["ok"]:
        raise RuntimeError(result["error"] + ("\n" + "\n".join(result["logs"][-20:]) if result["logs"] else ""))
    return result | {"files": ["script.js", "result.json"]}


def install(server):
    """Register the script job kind and the search and execute tools on the MCP server."""
    global _server
    _server = server
    jobs.register("code-mode", _run_job)
