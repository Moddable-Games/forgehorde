"""pixelfx effects for the Sprite editor (plugins/pixelfx, plugins/README.md).

The effects are third-party code (MIT, downloaded by plugins/pixelfx/install.py), so they run
in a sandboxed frame served from /pixelfx/: the frame page (plugins/pixelfx/host/host.html)
comes with a Content-Security-Policy that lets it load scripts only under /pixelfx/ and fetch
nothing, and the frame has no same-origin, so it never holds the UI cookie and cannot reach
/api. The editor asks it for frames by postMessage and gets pixels back.
"""
import json
import mimetypes
from pathlib import Path

from .config import ROOT

HOME = ROOT / "plugins" / "pixelfx"
INSTALLED = HOME / "installed"
HOST = HOME / "host"
TYPES = {".js": "text/javascript", ".html": "text/html", ".css": "text/css", ".json": "application/json"}


def status():
    record = INSTALLED / "installed.json"
    return {"installed": record.exists(), **(json.loads(record.read_text()) if record.exists() else {}),
            "frame": "/pixelfx/host/host.html", "licence": "MIT", "source": "https://github.com/patch-gg/pixelfx"}


def resolve(path):
    """The file for a /pixelfx/ path (host/... or src/... of the installed copy), or None."""
    parts = path.split("/")
    if not path or any(p in ("", ".", "..") for p in parts) or parts[0] not in ("host", "src"):
        return None
    base = HOST if parts[0] == "host" else INSTALLED / "src"
    file = base.joinpath(*parts[1:]).resolve()
    return file if file.is_file() and base.resolve() in file.parents else None


def media_type(file: Path):
    return TYPES.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"


def frame_policy(origin):
    p = f"{origin}/pixelfx/"
    return "; ".join(["default-src 'none'", f"script-src {p}", f"style-src {p}", "img-src data: blob:",
                      "connect-src 'none'", "base-uri 'none'", "form-action 'none'"])
