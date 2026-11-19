"""The gallery: every picture, sound and video a tool job made, in one list.

Each item is one output file of a finished tool job, with what made it (tool,
model, prompt, seed), what it cost (seconds, memory peak) and where it belongs
(the run's collection and label, when it was given one). The Gallery page
filters and compares these; "Run again" sends the job's own inputs back to its
tool, so anything in the gallery can be made again here.

A tool can name its end results (`results` in tool.json: file patterns such as
"*.mp4"): only those become items, and every other file of the run (depth
layers, a depth map, the web page) rides along as `parts` of the run's first
result, so one parallax run is one item, not nine. A run with no file
matching its patterns shows every file, as tools without `results` do.

Thumbnails are JPEGs made with macOS `sips` on first request and kept in
data/thumbs/<job>/<file>.jpg.
"""
import fnmatch
import json
import subprocess
from pathlib import Path

from . import tools
from .config import DATA
from .jobs import JOBS, output_path

THUMBS = DATA / "thumbs"
KINDS = {".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image", ".gif": "image",
         ".wav": "audio", ".mp3": "audio", ".flac": "audio", ".ogg": "audio",
         ".mp4": "video", ".webm": "video", ".mov": "video"}
PART_KINDS = {**KINDS, ".html": "page", ".mid": "midi", ".json": "data", ".pdf": "document", ".svg": "vector",
              ".psd": "layered"}


def _split(files, patterns):
    """(results, parts) of a run's files by the tool's `results` patterns."""
    if not patterns:
        return files, []
    results = [f for f in files if any(fnmatch.fnmatch(f, p) for p in patterns)]
    if not results:
        return files, []
    return results, [f for f in files if f not in results]
# The Studio editors' renders (server/forge/renders.py): the everyday copy is the item,
# the original a part. Not tools, so named here.
EDITOR_RESULTS = {"video-editor": ("Video editor", ["*.mp4"]), "audio-editor": ("Audio editor", ["*.mp3"]),
                  "sprite-editor": ("Sprite editor", ["*.gif", "*-frame.png"]),
                  "design-editor": ("Design editor", ["*.png", "*.jpg", "*.webp"])}
SDXL_STYLES = {"pixel-lora": "pixel-art LoRA", "pixel-party": "Pixel Party model"}


def _model(job, tool, data):
    """A short model name for filters, captions and comparison columns: the model the run
    reports (image and video tools, one tool for many models), else the tool's own
    `model_name`, else the tool's name."""
    if job["params"]["tool"] == "sdxl-image":
        return "SDXL"   # its style is the item's variant, so a comparison keeps SDXL in one column
    if data.get("model"):
        return data["model"] + (" + reference" if data.get("references") else "") \
            + (" + start picture" if data.get("start_picture") else "")
    return (tool or {}).get("model_name") or (tool["name"] if tool else job["params"]["tool"])


def _variant(job, data):
    """What else sets this item apart within its model: SDXL style, Kokoro voice, video decoder."""
    tool, inputs = job["params"]["tool"], job["params"]["inputs"]
    if tool == "sdxl-image":
        return SDXL_STYLES.get(inputs.get("style"))
    if tool == "kokoro-voices":
        return ", ".join(v for v in (inputs.get("voice"), inputs.get("treatment")) if v and v != "none") or None
    if tool == "video-models":
        return "tiny decoder" if str(data.get("decoder", "")).startswith("TAEHV") else data.get("decoder")
    return None


def listing():
    names = {t["id"]: t for t in tools.listing()}
    items = []
    for path in JOBS.glob("*.json"):
        job = json.loads(path.read_text())
        if job.get("kind") != "tool" or job.get("status") != "done":
            continue
        result = job.get("result") or {}
        data = result.get("data") or {}
        per_file = {i["file"]: i for i in data.get("images", []) if isinstance(i, dict) and "file" in i}
        tool = names.get(job["params"]["tool"])
        took = round(job["finished"] - job["started"], 1) if job.get("finished") and job.get("started") else None
        editor = EDITOR_RESULTS.get(job["params"]["tool"])
        if editor and not tool:
            tool = {"id": job["params"]["tool"], "name": editor[0], "results": editor[1]}
        shown, extra = _split(result.get("files", []), (tool or {}).get("results"))
        parts = [{"file": f, "kind": PART_KINDS.get(Path(f).suffix.lower(), "file"), "url": f"/api/outputs/{job['id']}/{f}",
                  "thumb": f"/api/thumbs/{job['id']}/{f}" if KINDS.get(Path(f).suffix.lower()) == "image" else None}
                 for f in extra if output_path(job["id"], f)]
        first = True
        for name in shown:
            kind = KINDS.get(Path(name).suffix.lower())
            if not kind or not output_path(job["id"], name):
                continue
            own = per_file.get(name, {})
            items.append({
                "job": job["id"], "file": name, "kind": kind, "url": f"/api/outputs/{job['id']}/{name}",
                "thumb": f"/api/thumbs/{job['id']}/{name}" if kind == "image" else None,
                "tool": job["params"]["tool"], "tool_name": tool["name"] if tool else job["params"]["tool"],
                "checker": bool((tool or {}).get("checker")),   # check reports and repaired copies
                "model": _model(job, tool, data),
                "variant": _variant(job, data),
                "licence": data.get("model_licence") or (tool or {}).get("licence"),
                "prompt": job["params"]["inputs"].get("prompt") or job["params"]["inputs"].get("text"),
                "seed": own.get("seed", job["params"]["inputs"].get("seed")),
                "seconds": own.get("seconds", took),
                "peak_gb": own.get("peak_gb") or (job.get("memory") or {}).get("peak_used_gb"),
                "collection": job["params"].get("collection"), "label": job["params"].get("label"),
                "inputs": job["params"]["inputs"], "who": job.get("who"), "made": job.get("finished"),
                "imported": job.get("imported"),
                "parts": parts if first else [],   # the run's other files, on its first result only
            })
            first = False
    items.sort(key=lambda i: (i["made"] or 0, i["file"]), reverse=True)
    return items


def thumb(job_id, name):
    """A 480 px JPEG of an output image, made once."""
    src = output_path(job_id, name)
    if not src or KINDS.get(src.suffix.lower()) != "image":
        return None
    out = THUMBS / job_id / f"{name}.jpg"
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
        out.parent.mkdir(parents=True, exist_ok=True)
        done = subprocess.run(["sips", "-Z", "480", "-s", "format", "jpeg", "-s", "formatOptions", "82",
                               str(src), "--out", str(out)], capture_output=True)
        if done.returncode != 0 or not out.exists():
            return src   # sips could not read it (an odd GIF): serve the original
    return out
