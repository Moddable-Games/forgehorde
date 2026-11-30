"""Renders from the Studio editors kept in the Gallery: a film's recording or a song's mix
becomes a finished job of its own (tool "video-editor" or "audio-editor", no queue), so
it shows in the Gallery, has provenance and can be the input of any tool.

The editor sends one file (a WebM recording, a WAV mix); ffmpeg adds the everyday copy
(MP4 for a film, MP3 for a song) when it is installed. The everyday copy is the
Gallery item; the original rides along as a part (gallery.EDITOR_RESULTS).
"""
import json
import os
import re
import shutil
import subprocess
import time
import uuid

from .config import VERSION
from .jobs import JOBS, OUTPUTS

EDITORS = {"video-editor": "Video editor", "audio-editor": "Audio editor", "sprite-editor": "Sprite editor",
           "design-editor": "Design editor", "scene-editor": "Scene editor"}


def ffmpeg():
    return shutil.which("ffmpeg") or next((p for p in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg") if os.path.exists(p)), None)


def stem(name, fallback):
    return re.sub(r"[^A-Za-z0-9-]+", "-", name or "").strip("-").lower()[:40] or fallback


def keep(tool, label, original, data, copy_args, copy_ext, inputs, result_data, who, collection, extra=None):
    """A done job holding `original` (file name) with `data` (bytes), plus an ffmpeg copy
    `<stem>.<copy_ext>` made with `copy_args` when ffmpeg can (copy_args None: no copy),
    plus `extra` files ({name: bytes}). Returns {job, files}."""
    now = time.time()
    job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    outdir = OUTPUTS / job_id
    outdir.mkdir(parents=True)
    (outdir / original).write_bytes(data)
    files = [original]
    for name, blob in (extra or {}).items():
        (outdir / name).write_bytes(blob)
        files.append(name)
    exe = ffmpeg() if copy_args is not None else None
    if exe:
        copy = outdir / (original.rsplit(".", 1)[0] + "." + copy_ext)
        done = subprocess.run([exe, "-y", "-loglevel", "error", "-i", str(outdir / original), *copy_args, str(copy)],
                              capture_output=True, timeout=900)
        if done.returncode == 0:
            files.insert(0, copy.name)
    job = {"id": job_id, "kind": "tool", "lane": "light",
           "params": {"tool": tool, "inputs": inputs, "collection": collection, "label": label},
           "who": who, "status": "done", "queued": now, "started": now, "finished": time.time(),
           "result": {"files": files, "data": result_data}, "error": None,
           "log": [f"rendered in the {EDITORS[tool]} from {json.dumps(inputs)}"]}
    (JOBS / f"{job_id}.json").write_text(json.dumps(job, indent=1))
    base = {"made_by": f"ForgeHorde {VERSION}", "job": job_id, "who": who,
            "made_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": tool, "tool_name": EDITORS[tool],
            "inputs": inputs, "result": result_data, "collection": collection, "label": label,
            "licence": "Made from the sources listed in result.sources; each carries its own provenance."}
    for name in files:
        (outdir / f"{name}.provenance.json").write_text(json.dumps(base | {"file": name}, indent=1))
    return {"job": job_id, "files": files}
