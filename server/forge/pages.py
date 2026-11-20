"""Web pages written by a model (the GLB coder's 3D scenes), shown live in the Gallery.

A model-made page is code nobody has read, so it never runs in ForgeHorde's own origin:

- It is served at /pages/<job>/<token>/<file>, where token is an HMAC of the job and file
  under a secret made at start-up. The Gallery listing (which needs a key) hands out the
  link; the route itself needs no cookie, so the page's requests carry none.
- Every response has a Content-Security-Policy with `sandbox allow-scripts allow-downloads`:
  the page gets an opaque origin even when opened in its own tab, so it cannot read the UI
  cookie or call /api as the owner. Scripts load only inline or from /pages/lib/ (three.js
  installed by plugins/three/install.py), and it may fetch only data: and blob: URLs.
- /api/outputs sends the same policy for these tools' HTML, so the link in a job's file list
  is just as safe.

Tools opt in with `"pages": "sandboxed"` in tool.json.
"""
import hashlib
import hmac
import secrets
from pathlib import Path

from . import tools
from .config import ROOT
from .jobs import get as job_get, output_path

SECRET = secrets.token_bytes(32)
LIB = ROOT / "plugins" / "three" / "installed"
PAGE_TYPES = (".html", ".htm", ".svg")


def token(job_id, name):
    return hmac.new(SECRET, f"{job_id}/{name}".encode(), hashlib.sha256).hexdigest()[:32]


def url(job_id, name):
    return f"/pages/{job_id}/{token(job_id, name)}/{name}"


def sandboxed_tool(job_id):
    """True when the job was run by a tool whose pages are model-made."""
    job = job_get(job_id)
    if not job or job.get("kind") != "tool":
        return False
    tool = tools.get(job["params"]["tool"])
    return bool(tool and tool.get("pages") == "sandboxed")


def resolve(job_id, tok, name):
    """The page file if the token matches and the job's tool makes sandboxed pages."""
    if not hmac.compare_digest(tok, token(job_id, name)) or not sandboxed_tool(job_id):
        return None
    path = output_path(job_id, name)
    return path if path and Path(path).suffix.lower() in PAGE_TYPES else None


def library(path):
    """A file of the installed three.js (build/, examples/jsm/), or None."""
    parts = path.split("/")
    if not path or any(p in ("", ".", "..") for p in parts) or parts[0] != "three":
        return None
    file = LIB.joinpath(*parts[1:]).resolve()
    return file if file.is_file() and LIB.resolve() in file.parents else None


def policy(origin):
    return "; ".join([
        "default-src 'none'",
        f"script-src 'unsafe-inline' {origin}/pages/lib/",
        "style-src 'unsafe-inline'",
        "img-src data: blob:",
        "font-src data:",
        "media-src data: blob:",
        "connect-src data: blob:",
        "worker-src blob:",
        "base-uri 'none'",
        "form-action 'none'",
        "sandbox allow-scripts allow-downloads",
    ])
