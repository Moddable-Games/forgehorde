"""The Scene editor's frame: three.js's own editor (plugins/three/install.py), served from
/scene-editor/ in a sandbox.

The frame page is ours (plugins/three/host/forgehorde.html, a copy of the editor's index.html
with its CDN links pointed at the installed copies, no service worker and no browser storage)
and is served at /scene-editor/editor/forgehorde.html so the editor's relative imports resolve.
Every page here carries a Content-Security-Policy with `sandbox`: the frame has an opaque origin
even when opened in its own tab, never gets the UI cookie and cannot call /api. Scripts and data
load only from /scene-editor/ (and blob: URLs the editor makes); scene scripts in the editor's
Play mode use eval, which stays inside the sandbox. The page talks to the Scene page
(js/scene.js) by postMessage only. The Lit render (forgehorde-lit.html, three.js r187 with
directed-lighting from /scene-editor/lit/) is a second frame under the same rules.
"""
import base64
import hashlib
import mimetypes
import re
from pathlib import Path

from .config import ROOT

INSTALLED = ROOT / "plugins" / "three" / "installed"
HOST = ROOT / "plugins" / "three" / "host"
HOST_FILES = {"forgehorde.html", "forgehorde.js", "forgehorde-ground.js", "forgehorde-realism.js", "forgehorde-shim.js", "forgehorde.css",
              "forgehorde-lit.html", "forgehorde-lit.js"}
TYPES = {".js": "text/javascript", ".json": "application/json", ".css": "text/css", ".html": "text/html",
         ".wasm": "application/wasm", ".hdr": "image/vnd.radiance", ".png": "image/png", ".jpg": "image/jpeg"}
IMPORTMAP = re.compile(rb'<script type="importmap">(.*?)</script>', re.S)


def installed():
    return (INSTALLED / "editor" / "js" / "Editor.js").exists()


def resolve(path):
    """The file for a /scene-editor/ path, or None."""
    parts = path.split("/")
    if not path or any(p in ("", ".", "..") for p in parts):
        return None
    if len(parts) == 2 and parts[0] == "editor" and parts[1] in HOST_FILES:
        file = HOST / parts[1]
        return file if file.is_file() else None
    if parts[0] not in ("editor", "build", "examples", "vendor", "hdri", "lit"):
        return None
    file = INSTALLED.joinpath(*parts).resolve()
    return file if file.is_file() and INSTALLED.resolve() in file.parents else None


def media_type(file):
    return TYPES.get(Path(file).suffix.lower()) or mimetypes.guess_type(str(file))[0] or "application/octet-stream"


def policy(origin, page):
    """CSP for a frame page: the import map (the one inline script) allowed by its hash."""
    s = f"{origin}/scene-editor/"
    hashes = " ".join(f"'sha256-{base64.b64encode(hashlib.sha256(m).digest()).decode()}'"
                      for m in IMPORTMAP.findall(Path(page).read_bytes()))
    return "; ".join([
        "default-src 'none'",
        f"script-src {s} blob: {hashes} 'unsafe-eval' 'wasm-unsafe-eval'",
        f"connect-src {s} blob: data:",
        f"style-src {s} 'unsafe-inline'",
        f"img-src {s} data: blob:",
        f"font-src {s} data:",
        "media-src blob: data:",
        "worker-src blob:",
        "base-uri 'none'",
        "form-action 'none'",
        "sandbox allow-scripts allow-modals allow-downloads allow-pointer-lock",
    ])
