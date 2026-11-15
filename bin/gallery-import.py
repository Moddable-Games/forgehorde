#!/usr/bin/env python3
"""Bring pictures made outside ForgeHorde's queue into the gallery as finished jobs.

Each one becomes a tool job record (data/jobs/<id>.json, its file in
data/outputs/<id>/, a provenance file beside it) holding the inputs that make it
again with that tool, so "Run again" on the Gallery page reproduces it. Use it
only for pictures that a ForgeHorde tool can make: the inputs must pass the
tool's own checks.

    bin/gallery-import.py <spec.json>

spec.json: {"collection": "...", "note": "where these came from",
            "items": [{"tool": "image-models", "inputs": {...}, "label": "title",
                       "file": "/abs/path.png", "seconds": 58.2, "peak_gb": 9.1, "made": <unix time>}],
            "tag": [{"job": "<existing job id>", "label": "title"}]}
An input value "file:<path>" is uploaded first (as a reference image would be).
"tag" puts jobs that already ran in ForgeHorde into the collection.
Run while the server is stopped or idle: it writes job files directly.
"""
import json
import shutil
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from forge import jobs, tools, uploads   # noqa: E402

spec = json.loads(Path(sys.argv[1]).read_text())
collection, note = spec["collection"], spec.get("note", "")
uploaded = {}

for item in spec.get("items", []):
    tool = tools.get(item["tool"])
    inputs = dict(item["inputs"])
    for key, value in inputs.items():
        if isinstance(value, str) and value.startswith("file:"):
            if value not in uploaded:
                uploaded[value] = uploads.save(Path(value[5:]).read_bytes())["id"]
            inputs[key] = uploaded[value]
    inputs = tools.validate(tool, inputs)
    src = Path(item["file"])
    made = item.get("made") or src.stat().st_mtime
    job_id = time.strftime("%Y%m%d-%H%M%S-", time.localtime(made)) + uuid.uuid4().hex[:6]
    outdir = jobs.OUTPUTS / job_id
    outdir.mkdir(parents=True)
    shutil.copy2(src, outdir / src.name)
    data = {**item.get("data", {}),
            "images": [{"file": src.name, "seed": inputs.get("seed"), "seconds": item.get("seconds"),
                        "peak_gb": item.get("peak_gb")}]}
    job = {"id": job_id, "kind": "tool", "lane": "heavy" if tool.get("heavy", True) else "light",
           "params": {"tool": tool["id"], "inputs": inputs, "collection": collection, "label": item.get("label")},
           "who": "import", "status": "done", "queued": made, "started": made - (item.get("seconds") or 0),
           "finished": made, "result": {"files": [src.name], "data": data}, "error": None,
           "log": [f"imported: {note}"], "imported": {"from": str(src), "note": note},
           "memory": {"peak_used_gb": item.get("peak_gb")}}
    (jobs.JOBS / f"{job_id}.json").write_text(json.dumps(job, indent=1))
    tools.write_provenance(job, tool, job["result"], outdir)
    print("imported", job_id, item.get("label"), src.name)

for tag in spec.get("tag", []):
    path = jobs.JOBS / f"{tag['job']}.json"
    job = json.loads(path.read_text())
    job["params"]["collection"], job["params"]["label"] = collection, tag.get("label")
    path.write_text(json.dumps(job, indent=1))
    print("tagged", tag["job"], tag.get("label"))
