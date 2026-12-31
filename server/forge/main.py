"""ForgeHorde: one local console for every model and tool we try.

    bin/forge            start (http://127.0.0.1:8765)

Serves the UI (index.html, css/, js/ from the project root), the REST API
(/api, docs at /api/docs) and the MCP server (/mcp), and runs the heavy-job
worker. Every /api and /mcp call goes to the audit log.
"""
import contextlib
import time

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import audit, bench, children, evals, events, jobs, mcp_server, pages, pixelfx, recipes, scene_editor, tools, wam  # noqa: F401  (bench, evals and tools register job kinds)
from .auth import UI_COOKIE, UI_TOKEN, identify, is_local
from .config import ROOT, SETTINGS, VERSION
from .routes import api
from .openai_api import v1
from .backends import mlx as _mlx

from .backends import ollama as _ollama


async def _download(job, outdir):
    """One job kind for every model download: an Ollama pull, or a Hugging Face repo
    (MLX models, and image models such as Z-Image-Turbo) into the HF cache."""
    if job["params"].get("backend") == "ollama":
        return await _ollama.pull(job, outdir)
    return await _mlx.download(job, outdir)


jobs.register("download", _download)

mcp_guarded, mcp_inner = mcp_server.app()


@contextlib.asynccontextmanager
async def lifespan(app):
    left = children.sweep()   # engines a hard-killed server left running
    if left:
        events.record("warn", "server", f"stopped {len(left)} engine process(es) left by the last run: {', '.join(left)}")
    workers = jobs.start()
    recipes.resume()
    async with mcp_server.server.session_manager.run():
        yield
    for w in workers:
        w.cancel()
    children.stop_all()


web = FastAPI(title="ForgeHorde", version=VERSION, lifespan=lifespan, docs_url="/api/docs", redoc_url=None,
              openapi_url="/api/openapi.json",
              description="Local models and tools. Send `Authorization: Bearer <forge key>`; see docs/API.md.")
web.include_router(api)
web.include_router(v1)


@web.middleware("http")
async def log_calls(request: Request, call_next):
    if not request.url.path.startswith(("/api/", "/v1/")) or request.url.path.startswith(("/api/docs", "/api/openapi")):
        response = await call_next(request)
        if request.url.path.startswith(("/js/", "/css/")) or request.url.path == "/":
            # ES modules import each other without ?v=, so always revalidate (cheap: ETag, 304)
            response.headers["Cache-Control"] = "no-cache"
        return response
    started = time.time()
    try:
        response = await call_next(request)
    except Exception as e:
        import traceback
        events.record("error", "server", f"{request.method} {request.url.path}: {e}", detail=traceback.format_exc(limit=8))
        response = JSONResponse({"detail": f"server error: {e} (details on the Logs page)"}, 500)
    c = getattr(request.state, "caller", None)
    if c and c.via == "ui" and request.url.path == "/api/status":
        return response   # the page's own 5 s heartbeat; agents' status calls are still logged
    audit.record(c.name if c else "anonymous", c.via if c else "rest", f"{request.method} {request.url.path}",
                 response.status_code, (time.time() - started) * 1000, int(request.headers.get("content-length") or 0))
    return response


@web.get("/")
def index(request: Request):
    response = FileResponse(ROOT / "index.html")
    host = request.client.host if request.client else ""
    if SETTINGS["ui_owner_on_localhost"] and is_local(host):
        response.set_cookie(UI_COOKIE, UI_TOKEN, httponly=True, samesite="strict")
    return response


BAKE_PAGE = ('<!doctype html><meta charset="utf-8"><title>ForgeHorde bake</title>'
             '<script type="module" src="/js/bake.js"></script>')


@web.get("/bake")
def bake_page(request: Request):
    """The headless page that bakes effect layers for API saves (server/forge/bake.py)."""
    if not is_local(request.client.host if request.client else ""):
        return JSONResponse({"error": "local only"}, 403)
    return HTMLResponse(BAKE_PAGE, headers={"Cache-Control": "no-store"})


for folder in ("css", "js", "img", "fonts"):
    if (ROOT / folder).exists():
        web.mount(f"/{folder}", StaticFiles(directory=ROOT / folder), name=folder)




if (ROOT / "docs" / "trials").exists():
    web.mount("/trials", StaticFiles(directory=ROOT / "docs" / "trials"), name="trials")


@web.get("/wam/{path:path}")
def wam_file(path: str, request: Request):
    """WAM instruments for the Audio editor's sandboxed frames (server/forge/wam.py)."""
    found = wam.resolve(path)
    if not found:
        return JSONResponse({"error": "no such file"}, 404)
    file, kind = found
    response = FileResponse(file, media_type=wam.media_type(file))
    response.headers["Access-Control-Allow-Origin"] = "*"   # the frame's origin is opaque ("null")
    response.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    if kind == "host" or path.startswith("host/"):
        response.headers["Cache-Control"] = "no-cache"
    if kind == "host":
        response.headers["Content-Security-Policy"] = wam.frame_policy(f"{request.url.scheme}://{request.url.netloc}")
    return response


@web.get("/pixelfx/{path:path}")
def pixelfx_file(path: str, request: Request):
    """pixelfx effects for the Sprite editor's sandboxed frame (server/forge/pixelfx.py)."""
    file = pixelfx.resolve(path)
    if not file:
        return JSONResponse({"error": "no such file"}, 404)
    response = FileResponse(file, media_type=pixelfx.media_type(file))
    response.headers["Access-Control-Allow-Origin"] = "*"   # the frame's origin is opaque ("null")
    response.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    if path.startswith("host/"):
        response.headers["Cache-Control"] = "no-cache"
    if file.suffix == ".html":
        response.headers["Content-Security-Policy"] = pixelfx.frame_policy(f"{request.url.scheme}://{request.url.netloc}")
    return response


@web.get("/scene-editor/{path:path}")
def scene_editor_file(path: str, request: Request):
    """three.js's editor for the Scene page's sandboxed frame (server/forge/scene_editor.py)."""
    file = scene_editor.resolve(path)
    if not file:
        return JSONResponse({"error": "no such file"}, 404)
    response = FileResponse(file, media_type=scene_editor.media_type(file))
    response.headers["Access-Control-Allow-Origin"] = "*"   # the frame's origin is opaque ("null")
    response.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    if file.suffix == ".html":
        response.headers["Content-Security-Policy"] = scene_editor.policy(f"{request.url.scheme}://{request.url.netloc}", file)
    if file.parent == scene_editor.HOST:
        response.headers["Cache-Control"] = "no-cache"
    return response


@web.get("/pages/lib/{path:path}")
def page_library(path: str):
    """three.js for model-made pages (server/forge/pages.py); their origin is opaque."""
    file = pages.library(path)
    if not file:
        return JSONResponse({"error": "no such file"}, 404)
    response = FileResponse(file, media_type="text/javascript" if file.suffix == ".js" else None)
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    return response


@web.get("/pages/{job_id}/{token}/{name:path}")
def page_file(job_id: str, token: str, name: str, request: Request):
    """A model-made page, sandboxed (server/forge/pages.py): no cookie needed, none usable."""
    file = pages.resolve(job_id, token, name) if job_id.replace("-", "").isalnum() else None
    if not file:
        return JSONResponse({"error": "no such page"}, 404)
    response = FileResponse(file, media_type="text/html; charset=utf-8" if file.suffix != ".svg" else "image/svg+xml")
    response.headers["Content-Security-Policy"] = pages.policy(f"{request.url.scheme}://{request.url.netloc}")
    response.headers["Cache-Control"] = "no-cache"
    return response


@web.get("/llms.txt")
def llms():
    return FileResponse(ROOT / "llms.txt", media_type="text/plain; charset=utf-8")


@web.get("/AGENTS.md")
def agents():
    return FileResponse(ROOT / "AGENTS.md", media_type="text/markdown; charset=utf-8")


@web.get("/docs/{name}")
def doc(name: str):
    path = ROOT / "docs" / name
    if not name.endswith(".md") or "/" in name or not path.is_file():
        return JSONResponse({"error": "no such doc"}, 404)
    return FileResponse(path, media_type="text/markdown; charset=utf-8")


async def app(scope, receive, send):
    """MCP at /mcp, everything else to the web app."""
    if scope["type"] == "http" and scope["path"].rstrip("/") == "/mcp":
        scope = dict(scope, path="/mcp")
        await mcp_guarded(scope, receive, send)
        return
    await web(scope, receive, send)
