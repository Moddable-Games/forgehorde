"""The gallery: every picture, sound, video and 3D scene a tool job made, in one list.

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

Model-made pages (tools with `"pages": "sandboxed"`, the GLB coder's 3D scenes) are items
of kind "scene"; their url is the sandboxed /pages/ link (server/forge/pages.py).

Thumbnails are JPEGs made with macOS `sips` on first request and kept in
data/thumbs/<job>/<file>.jpg.
"""
import fnmatch
import json
import re
import subprocess
import tempfile
import threading
from pathlib import Path

from . import cast, curation, locations, pages, renders, tools
from .config import DATA, SETTINGS
from .jobs import JOBS, output_path

THUMBS = DATA / "thumbs"
KINDS = {".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image", ".gif": "image",
         ".wav": "audio", ".mp3": "audio", ".flac": "audio", ".ogg": "audio",
         ".mp4": "video", ".webm": "video", ".mov": "video"}
PART_KINDS = {**KINDS, ".html": "page", ".mid": "midi", ".json": "data", ".pdf": "document", ".svg": "vector",
              ".psd": "layered", ".glb": "model", ".txt": "text", ".md": "text"}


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
                  "design-editor": ("Design editor", ["*.png", "*.jpg", "*.webp"]),
                  "scene-editor": ("Scene editor", ["*.png", "*.glb"])}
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


def _variant(job, data, name=None):
    """What else sets this item apart within its model: SDXL style, Kokoro voice, video decoder,
    which take of a new voice."""
    tool, inputs = job["params"]["tool"], job["params"]["inputs"]
    if tool == "voice-clone" and name:
        own = next((i for i in data.get("images", []) if i.get("file") == name), {})
        take = name.removeprefix("take-").split(".")[0]
        return f"take {take}, seed {own.get('seed')}" if own else None
    if tool == "sdxl-image":
        return SDXL_STYLES.get(inputs.get("style"))
    if tool == "kokoro-voices":
        return ", ".join(v for v in (inputs.get("voice"), inputs.get("treatment")) if v and v != "none") or None
    if tool == "video-models":
        return "tiny decoder" if str(data.get("decoder", "")).startswith("TAEHV") else data.get("decoder")
    return None


def _filed():
    """{"<job>/<file>": [{"book", "id", "kind"}]}: files already in a person's or place's media."""
    out = {}
    for book, mod in (("cast", cast), ("locations", locations)):
        for e in mod.BOOK.listing(fields=("id", "name")):
            for m in (mod.BOOK.get(e["id"]) or {}).get("media") or []:
                src = m.get("src", "")
                if src.startswith("job:") and m.get("status") != "rejected":
                    out.setdefault(src[4:], []).append({"book": book, "id": e["id"], "kind": m.get("kind"),
                                                        "status": m.get("status") or "waiting"})
    return out


def _results(tool, result):
    """The patterns naming a run's own results: the run's ("items" in its data, as a design's
    layers for a film say), else its tool's."""
    return (result.get("data") or {}).get("items") or (tool or {}).get("results")


def _items_and_parts(files, results):
    """_split, then a result with no item kind of its own (a GLB kept beside a picture) moves
    to the parts, so it is listed with that item and goes with it when the item is deleted."""
    shown, extra = _split(files, results)
    own = lambda f: KINDS.get(Path(f).suffix.lower()) or Path(f).suffix.lower() in pages.PAGE_TYPES \
        or Path(f).suffix.lower() not in PART_KINDS
    return [f for f in shown if own(f)], extra + [f for f in shown if not own(f)]


def listing(job_id=None):
    names = {t["id"]: t for t in tools.listing()}
    notes, filed = curation.records(), _filed()
    items = []
    if job_id and not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{6}", job_id):
        return items
    for path in ([JOBS / f"{job_id}.json"] if job_id else JOBS.glob("*.json")):
        if not path.exists():
            continue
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
        shown, extra = _items_and_parts(result.get("files", []), _results(tool, result))
        parts = [{"file": f, "kind": PART_KINDS.get(Path(f).suffix.lower(), "file"), "url": f"/api/outputs/{job['id']}/{f}",
                  "thumb": f"/api/thumbs/{job['id']}/{f}" if KINDS.get(Path(f).suffix.lower()) == "image" else None}
                 for f in extra if output_path(job["id"], f)]
        first = True
        for name in shown:
            kind = KINDS.get(Path(name).suffix.lower())
            if not kind and (tool or {}).get("pages") == "sandboxed" and name.lower().endswith(pages.PAGE_TYPES):
                kind = "scene"   # a model-made page, shown live in a sandboxed frame
            if not kind or not output_path(job["id"], name):
                continue
            own = per_file.get(name, {})
            items.append({
                "job": job["id"], "file": name, "kind": kind,
                "url": pages.url(job["id"], name) if kind == "scene" else f"/api/outputs/{job['id']}/{name}",
                "thumb": f"/api/thumbs/{job['id']}/{name}" if kind in ("image", "scene") else None,
                "tool": job["params"]["tool"], "tool_name": tool["name"] if tool else job["params"]["tool"],
                "checker": bool((tool or {}).get("checker")),   # check reports and repaired copies
                # a run of several models (Redraw's ticked models and strengths) names each file's own
                "model": own.get("model") or _model(job, tool, data),
                "variant": own.get("variant") or _variant(job, data, name),
                "licence": data.get("model_licence") or (tool or {}).get("licence"),
                "prompt": job["params"]["inputs"].get("prompt") or job["params"]["inputs"].get("text"),
                "seed": own.get("seed", job["params"]["inputs"].get("seed")),
                "seconds": own.get("seconds", took),
                "peak_gb": own.get("peak_gb") or (job.get("memory") or {}).get("peak_used_gb"),
                "collection": job["params"].get("collection"), "label": job["params"].get("label"),
                "person": job["params"].get("person"), "person_name": job["params"].get("person_name"),
                "inputs": job["params"]["inputs"], "who": job.get("who"), "made": job.get("finished"),
                "imported": job.get("imported"),
                "parts": parts if first else [],   # the run's other files, on its first result only
                **_curated(job["id"], name, notes, filed),
            })
            first = False
    items.sort(key=lambda i: (i["made"] or 0, i["file"]), reverse=True)
    return items


def delete_plan(keys):
    """What deleting these results really removes: the files themselves, plus a run's
    parts (depth layers, the web page, an editor render's original) when no other result
    of that run is left to carry them. Results of one run are curated one by one; parts
    always go with the run's last result. Returns (results, parts) as "<job>/<file>" keys."""
    names = {t["id"]: t for t in tools.listing()}
    by_job = {}
    for k in keys:
        job_id, name = k.split("/", 1)
        by_job.setdefault(job_id, set()).add(name)
    parts = []
    for job_id, going in by_job.items():
        path = JOBS / f"{job_id}.json"
        if not path.exists():
            continue
        job = json.loads(path.read_text())
        tool = names.get(job["params"]["tool"])
        editor = EDITOR_RESULTS.get(job["params"]["tool"])
        if editor and not tool:
            tool = {"results": editor[1]}
        shown, extra = _items_and_parts((job.get("result") or {}).get("files", []), _results(tool, job.get("result") or {}))
        if not [f for f in shown if f not in going and output_path(job_id, f)]:
            parts += [f"{job_id}/{f}" for f in extra if output_path(job_id, f)]
    return list(keys), parts


def curated(rows):
    """Curate's stored results with where each file is filed now (for the change routes)."""
    filed = _filed()
    return [{"job": r["job"], "file": r["file"], **_curated(r["job"], r["file"], None, filed)} for r in rows]


def _curated(job, name, notes, filed):
    """Title, description, tags and status (Curate). A file approved on a person or place
    (kept there) counts as kept here; one only waiting there stays in the inbox, because
    scripts file pictures for review and that is not the owner's decision. Where it is filed
    comes from People and Places as they are now, so a deleted person or place (or a removed
    media item) drops off the list."""
    r = curation.record(job, name, notes)
    placed = filed.get(curation.key(job, name), [])
    approved = any(p.get("status") == "kept" for p in placed)
    status = "kept" if not r["chosen"] and approved else r["status"]
    return {**r, "placed": placed, "status": status}


CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
_SHOOTING = threading.Lock()


def _scene_still(job_id, name, out):
    """A still of a model-made 3D page for its Gallery tile: headless Chrome (WebGL on
    SwiftShader) opens the page through the same sandboxed /pages/ link the Gallery uses,
    lets it run for 10 s of virtual time and takes a 900 px square screenshot. Throwaway
    browser profile; about 6 s. None if Chrome is missing or the shot fails."""
    if not Path(CHROME).exists():
        return None
    link = f"http://{SETTINGS['host']}:{SETTINGS['port']}{pages.url(job_id, name)}"
    png = out.with_suffix(".png")
    with _SHOOTING, tempfile.TemporaryDirectory() as profile:
        try:
            subprocess.run([CHROME, "--headless=new", f"--user-data-dir={profile}", "--use-angle=swiftshader",
                            "--enable-unsafe-swiftshader", "--hide-scrollbars", "--mute-audio", "--no-first-run",
                            "--window-size=900,900", "--virtual-time-budget=10000", f"--screenshot={png}", link],
                           capture_output=True, timeout=60)
        except subprocess.TimeoutExpired:
            return None
    if not png.exists():
        return None
    subprocess.run(["sips", "-Z", "480", "-s", "format", "jpeg", "-s", "formatOptions", "82", str(png), "--out", str(out)],
                   capture_output=True)
    png.unlink()
    return out if out.exists() else None


def _video_still(src, out):
    """A frame one second in (the first, for a shorter clip), shown until the video is played."""
    if out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
        return out
    tool = renders.ffmpeg()
    if not tool:
        return None
    out.parent.mkdir(parents=True, exist_ok=True)
    for at in ("1", "0"):
        subprocess.run([tool, "-v", "error", "-y", "-ss", at, "-i", str(src), "-frames:v", "1",
                        "-vf", "scale=480:480:force_original_aspect_ratio=decrease", "-update", "1", str(out)],
                       capture_output=True, timeout=30)
        if out.exists() and out.stat().st_size:
            return out
    return None


def thumb(job_id, name):
    """A 480 px JPEG of an output image, made once; for a video a frame of it, for a 3D scene a
    still of the page."""
    src = output_path(job_id, name)
    if src and src.suffix.lower() in pages.PAGE_TYPES and pages.sandboxed_tool(job_id):
        out = THUMBS / job_id / f"{name}.jpg"
        if out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
            return out
        out.parent.mkdir(parents=True, exist_ok=True)
        return _scene_still(job_id, name, out)
    kind = KINDS.get(src.suffix.lower()) if src else None
    if kind == "video":
        return _video_still(src, THUMBS / job_id / f"{name}.jpg")
    if kind != "image":
        return None
    out = THUMBS / job_id / f"{name}.jpg"
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
        out.parent.mkdir(parents=True, exist_ok=True)
        done = subprocess.run(["sips", "-Z", "480", "-s", "format", "jpeg", "-s", "formatOptions", "82",
                               str(src), "--out", str(out)], capture_output=True)
        if done.returncode != 0 or not out.exists():
            return src   # sips could not read it (an odd GIF): serve the original
    return out
