"""ForgeHorde as an MCP server (streamable HTTP at /mcp), for any agent with a key.

Same keys, scopes and audit log as the REST API: the ASGI guard below reads
the Bearer key before MCP sees the request, and each tool checks its scope.
Documented in docs/MCP.md.
"""
import base64
import functools
import json
import time

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import audit, backends, bench, conversations, events, jobs, tools, uploads
from .auth import current, identify
from .config import VERSION

server = MCPServer(
    name="forge",
    version=VERSION,
    instructions=("ForgeHorde runs local AI models on Mark's machine. Use list_models then chat to talk to a local "
                  "LLM; list_tools then run_tool to start a tool job (voices, image cut-outs, and more as they are added; "
                  "upload_image first for a tool that takes an image), "
                  "then get_job until it is done and read_output for its files. Heavy jobs run one at a time."),
)


def _need(scope):
    c = current.get()
    if not c or scope not in c.scopes:
        raise PermissionError(f"this key lacks the '{scope}' scope")
    return c


def _logged(name, scope):
    """Scope check plus one audit line per tool call."""
    def wrap(fn):
        @functools.wraps(fn)   # keeps the signature MCP reads for the tool's schema
        async def inner(*args, **kwargs):
            started = time.time()
            c = current.get()
            try:
                _need(scope)
                result = await fn(*args, **kwargs)
                audit.record(c.name if c else "?", "mcp", name, 200, (time.time() - started) * 1000)
                return result
            except Exception as e:
                audit.record(c.name if c else "?", "mcp", name, 403 if isinstance(e, PermissionError) else 500,
                             (time.time() - started) * 1000, detail=str(e)[:200])
                if not isinstance(e, PermissionError):
                    events.record("error", "mcp", f"{name} failed for {c.name if c else '?'}: {e}")
                raise ToolError(str(e)) from e   # the agent sees the reason, not a bare failure
        return inner
    return wrap


@server.tool()
@_logged("list_models", "chat")
async def list_models() -> list[dict]:
    """Local models available to chat with (ids like ollama:qwen3.5:9b or mlx:<repo>), with size and quantisation."""
    return await backends.all_models()


@server.tool()
@_logged("chat", "chat")
async def chat(model: str, message: str, system: str = "", conversation_id: str = "",
               temperature: float = 0.7, think: bool = False) -> dict:
    """Send one message to a local model and get the whole answer. Pass conversation_id to continue a saved
    conversation (the answer returns it); leave it empty to start a new saved one."""
    convo = conversations.get(conversation_id) if conversation_id else None
    if conversation_id and not convo:
        raise ValueError("no such conversation")
    if not convo:
        convo = conversations.new(model, system, message[:60])
    elif system:
        convo["system"] = system
    convo["model"] = model
    convo["messages"].append({"role": "user", "content": message, "at": time.strftime("%H:%M")})
    answer = {"content": "", "thinking": "", "stats": {}}
    async for piece in backends.chat(model, conversations.prompt_messages(convo), {"temperature": temperature}, think):
        backends.absorb(answer, piece)
    convo["messages"].append({"role": "assistant", **answer, "model": model, "at": time.strftime("%H:%M")})
    conversations.save(convo)
    return {"conversation_id": convo["id"], "answer": answer["content"], "stats": answer["stats"]}


@server.tool()
@_logged("list_tools", "run-tools")
async def list_tools() -> list[dict]:
    """Tools ForgeHorde can run, with their inputs (types, defaults, allowed choices) and outputs."""
    return tools.listing()


@server.tool()
@_logged("run_tool", "run-tools")
async def run_tool(tool_id: str, inputs_json: str = "{}", collection: str = "", label: str = "") -> dict:
    """Queue a tool job. inputs_json is a JSON object of the tool's inputs (see list_tools). collection groups
    runs on the Gallery page (a trial or a batch) and label names this run in it (for example the prompt's
    short name). Returns the job; poll get_job until status is done or failed."""
    return tools.submit(tool_id, json.loads(inputs_json), current.get().name, collection or None, label or None)


@server.tool()
@_logged("upload_image", "run-tools")
async def upload_image(data_base64: str) -> dict:
    """Upload an image (PNG, JPEG, WebP or GIF, base64, up to 25 MB) for a tool's image input. Returns {id}:
    pass the id as that input's value in run_tool. A file another job made can be passed instead as
    "job:<job id>/<file>" without uploading."""
    return uploads.save(base64.b64decode(data_base64, validate=True))


@server.tool()
@_logged("get_job", "read-outputs")
async def get_job(job_id: str) -> dict:
    """A job's status, log and result (files are read with read_output)."""
    job = jobs.get(job_id)
    if not job:
        raise ValueError("no such job")
    return job


@server.tool()
@_logged("read_output", "read-outputs")
async def read_output(job_id: str, name: str) -> dict:
    """A job's output file: text files come back as text; other files as their local path and the URL to fetch
    them from the REST API with the same key."""
    if "/" in name or name.startswith("."):
        raise ValueError("bad name")
    path = jobs.OUTPUTS / job_id / name
    if not path.is_file():
        raise ValueError("no such file")
    if path.suffix in (".txt", ".json", ".md", ".py", ".csv"):
        return {"name": name, "text": path.read_text()[:200_000]}
    return {"name": name, "path": str(path), "bytes": path.stat().st_size, "url": f"/api/outputs/{job_id}/{name}"}


@server.tool()
@_logged("list_conversations", "read-outputs")
async def list_conversations() -> list[dict]:
    """Saved conversations, newest first."""
    return conversations.listing()


@server.tool()
@_logged("bench_tasks", "read-outputs")
async def bench_tasks() -> list[dict]:
    """Coding bench tasks (prompt and tests) that run_bench can give to several models."""
    return bench.public()


@server.tool()
@_logged("run_bench", "run-tools")
async def run_bench(task: str, models: list[str], run_tests: bool = True) -> dict:
    """Queue a coding bench run: the task to each model in turn, then its tests on each answer. task "all" runs
    every task and returns a scoreboard (passed, tok/s, time per model) in the job's result."""
    return bench.submit(task, models, current.get().name, run_tests)


def app():
    """The MCP ASGI app behind a key check (no key, or a bad one: 401 before MCP runs)."""
    inner = server.streamable_http_app(streamable_http_path="/mcp", stateless_http=True, json_response=True)

    async def guarded(scope, receive, send):
        if scope["type"] != "http":
            return await inner(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        cookies = {}
        for part in headers.get("cookie", "").split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                cookies[k] = v
        c = identify(headers, cookies, (scope.get("client") or ("", 0))[0])
        if not c:
            audit.record("anonymous", "mcp", "connect", 401, 0)
            body = b'{"error": "send Authorization: Bearer <forge key>"}'
            await send({"type": "http.response.start", "status": 401,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": body})
            return
        c.via = "mcp"
        current.set(c)
        await inner(scope, receive, send)

    return guarded, inner
