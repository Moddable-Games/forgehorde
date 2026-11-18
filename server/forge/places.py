"""Saving Gallery files into folders on this machine (a game's art folder, the Desktop),
each with its provenance beside it, the way bin/forge-copy does from the command line.

Places are named roots (settings "save_places"); a save names a place and a folder
inside it, never a free path, so nothing lands outside those roots. Existing files are
kept: a new copy gets a numbered name unless the save asks to replace.
"""
import json
import re
import shutil
from pathlib import Path

from .config import ROOT, SETTINGS
from .jobs import JOBS, OUTPUTS, output_path

SKIP = {"node_modules", "__pycache__", "venv", ".venv", "dist", "build"}
PART = re.compile(r"[^/\\\0]{1,120}")


def places():
    """{name: Path} of the roots that exist."""
    out = {}
    for name, path in SETTINGS["save_places"].items():
        p = Path(path).expanduser()
        if p.is_dir():
            out[name] = p.resolve()
    return out


def _folder(place, path, make=False):
    """The folder `path` (slash-separated, relative) inside place, checked to stay inside."""
    root = places().get(place)
    if not root:
        raise ValueError("no such place")
    parts = [p for p in str(path or "").split("/") if p]
    if any(p in (".", "..") or p.startswith(".") or not PART.fullmatch(p) for p in parts):
        raise ValueError("folder names cannot start with a dot or hold slashes")
    folder = root.joinpath(*parts)
    if make:
        folder.mkdir(parents=True, exist_ok=True)
    folder = folder.resolve()
    if not folder.is_relative_to(root):
        raise ValueError("that folder is outside the place")
    if not folder.is_dir():
        raise ValueError("no such folder")
    return folder


def folders(place, path):
    """The folders inside one (hidden ones and build folders left out), and how many files."""
    folder = _folder(place, path)
    subs, files = [], 0
    for p in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if p.name.startswith("."):
            continue
        if p.is_dir() and p.name not in SKIP:
            subs.append(p.name)
        elif p.is_file():
            files += 1
    return {"place": place, "path": "/".join(folder.relative_to(places()[place]).parts), "folders": subs[:500], "files": files}


def provenance(job_id, name):
    """The file's provenance: its sidecar, or one rebuilt from the job record."""
    sidecar = OUTPUTS / job_id / f"{name}.provenance.json"
    if sidecar.exists():
        return json.loads(sidecar.read_text())
    job = json.loads((JOBS / f"{job_id}.json").read_text())
    tool = {}
    if job["kind"] == "tool":
        manifest = ROOT / "tools" / job["params"]["tool"] / "tool.json"
        tool = json.loads(manifest.read_text()) if manifest.exists() else {}
    return {"made_by": "ForgeHorde", "job": job_id, "who": job["who"], "made_at": job.get("finished"),
            "tool": tool.get("id"), "tool_name": tool.get("name"), "model": tool.get("model"),
            "licence": tool.get("licence"), "source": tool.get("source"),
            "inputs": job["params"].get("inputs", job["params"]), "result": (job.get("result") or {}).get("data"),
            "file": name, "rebuilt": True}


def _free(dest):
    """dest, or dest with -2, -3 ... before the extension when it exists."""
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    for n in range(2, 1000):
        cand = dest.with_name(f"{stem}-{n}{suffix}")
        if not cand.exists():
            return cand
    raise ValueError(f"{dest.name}: too many copies already")


def save(job_id, files, place, path, new_folder="", replace=False, who=""):
    """Copy a job's files into place/path[/new_folder]; returns the paths written."""
    if not files:
        raise ValueError("no files named")
    target = _folder(place, path)
    if new_folder:
        target = _folder(place, "/".join(p for p in (str(path or ""), new_folder.strip()) if p), make=True)
    written = []
    for name in files:
        src = output_path(job_id, name)
        if not src:
            raise ValueError(f"{name}: not a file of job {job_id}")
        dest = target / Path(name).name
        if not replace:
            dest = _free(dest)
        shutil.copy2(src, dest)
        prov = provenance(job_id, name) | {"copied_to": str(dest), "copied_by": who}
        dest.with_name(dest.name + ".provenance.json").write_text(json.dumps(prov, indent=1, ensure_ascii=False))
        written.append(str(dest))
    return {"folder": str(target), "files": written}
