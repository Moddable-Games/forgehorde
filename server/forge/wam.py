"""WAM instruments for the Audio editor (plugins/wam, plugins/README.md).

The plug-ins are downloaded by plugins/wam/install.py into plugins/wam/installed/ (never
committed). The editor runs each one in a sandboxed frame served from /wam/: the frame
page (plugins/wam/host/host.html) is sent with a Content-Security-Policy that lets it load
and fetch only under /wam/, and the frame has no same-origin, so the UI cookie never goes
with its requests: a plug-in cannot reach /api.
"""
import json
import mimetypes
import re
from pathlib import Path

from .config import ROOT

HOME = ROOT / "plugins" / "wam"
INSTALLED = HOME / "installed"
HOST = HOME / "host"
ID = re.compile(r"^[a-z0-9-]{1,40}$")
TYPES = {".wasm": "application/wasm", ".js": "text/javascript", ".json": "application/json",
         ".css": "text/css", ".html": "text/html", ".xml": "text/xml"}


def catalogue():
    return json.loads((HOME / "catalogue.json").read_text())


def listing():
    """Every plug-in in the catalogue: {id, name, api, about, author, licence, source, installed}."""
    have = {}
    record = INSTALLED / "installed.json"
    if record.exists():
        have = json.loads(record.read_text())
    out = []
    for p in catalogue()["plugins"]:
        folder = INSTALLED / ("legacy" if p["api"] == "wam1" else "wam2") / p["id"]
        out.append({k: p.get(k) for k in ("id", "name", "api", "about", "author", "licence", "source")}
                   | {"installed": p["id"] in have and folder.is_dir(),
                      "frame": f"/wam/{'legacy' if p['api'] == 'wam1' else 'wam2'}/{p['id']}/host.html"})
    return out


def known(plugin_id):
    return any(p["id"] == plugin_id for p in catalogue()["plugins"])


def resolve(path):
    """(file, kind) for a /wam/ path, kind "host" for the frame page; None if not served."""
    parts = path.split("/")
    if not path or any(p in ("", ".", "..") for p in parts):
        return None
    if parts[-1] == "host.html":
        if len(parts) == 3 and parts[0] in ("legacy", "wam2") and ID.match(parts[1]) \
                and (INSTALLED / parts[0] / parts[1]).is_dir():
            return HOST / "host.html", "host"
        return None
    base = HOST if parts[0] == "host" else INSTALLED
    rest = parts[1:] if parts[0] == "host" else parts
    file = base.joinpath(*rest).resolve()
    if not file.is_file() or base.resolve() not in file.parents:
        return None
    return file, "file"


def media_type(file: Path):
    return TYPES.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"


def frame_policy(origin):
    """The frame page's Content-Security-Policy: everything only from /wam/ (WAM 2's SDK
    loads its processors from blob: URLs; the webpack builds use eval)."""
    w = f"{origin}/wam/"
    return "; ".join([
        "default-src 'none'",
        f"script-src {w} blob: 'unsafe-eval' 'wasm-unsafe-eval'",
        f"connect-src {w} blob: data:",
        f"style-src {w}",
        f"img-src {w} data: blob:",
        f"font-src {w}",
        "worker-src blob:",
        "base-uri 'none'",
        "form-action 'none'",
    ])
