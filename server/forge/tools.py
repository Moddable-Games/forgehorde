"""Tool plug-ins.

A tool is a folder with a `tool.json` manifest and an entry script:

  tools/<id>/tool.json   {"id", "name", "summary", "runtime", "entry", "heavy", "heavy_when",
                          "inputs": {<name>: {"type", "label", "default", "choices"|"choices_from", ...}},
                          types: text, number, choice, image and audio (an upload id or job:<id>/<file>;
                          run.py receives the file's path), points (clicks on an image input:
                          [[x, y, 1 include | 0 exclude], ...] in image pixels; "image": <input>)
                          "outputs": ["audio"|"image"|"text"|"json"|"file"], "licence", "source"}
  tools/<id>/run.py      reads one JSON object on stdin: {"inputs": {...}, "outdir": "<folder>"}
                         writes files into outdir, prints progress lines on stderr,
                         and prints one JSON object on its last stdout line:
                         {"files": ["name.wav", ...], "text": "...", "data": {...}}

`heavy_when` ({<input>: [values]}) puts a light tool's run in the heavy lane when an input
takes one of those values (parallax with the Klein fill: Depth Small alone is light, Klein
is not).

`runtime` names a Python interpreter from settings (forge, audio, ...), so a
tool runs in whatever environment already has its model installed, without
ForgeHorde importing torch or anything heavy. `choices_from` points at a JSON file
(relative to the tool folder) listing allowed values, for long lists such as
voices. Every run is a job on the one-at-a-time queue.
"""
import asyncio
import json
import os
import signal
import time
from pathlib import Path

from . import children, jobs, uploads
from .config import SETTINGS


def _manifests():
    found = {}
    for folder in SETTINGS["tool_dirs"]:
        for manifest in sorted(Path(folder).glob("*/tool.json")):
            tool = json.loads(manifest.read_text())
            tool["dir"] = str(manifest.parent)
            for spec in tool.get("inputs", {}).values():
                if "choices_from" in spec:
                    spec["choices"] = json.loads((manifest.parent / spec.pop("choices_from")).read_text())
            found[tool["id"]] = tool
    return found


def listing():
    return [{k: v for k, v in t.items() if k != "dir"} for t in _manifests().values()]


def get(tool_id):
    return _manifests().get(tool_id)


def validate(tool, inputs):
    clean = {}
    for name, spec in tool.get("inputs", {}).items():
        value = inputs.get(name, spec.get("default"))
        if value == "" and spec["type"] in ("image", "audio", "video", "number"):
            value = None   # an optional field left empty
        if value is None:
            if spec.get("required"):
                raise ValueError(f"{name} is required")
            continue
        if spec["type"] == "number":
            value = float(value)
            if "min" in spec and value < spec["min"] or "max" in spec and value > spec["max"]:
                raise ValueError(f"{name} must be between {spec.get('min')} and {spec.get('max')}")
        elif spec["type"] in ("image", "audio", "video"):
            uploads.resolve(value, spec["type"])   # raises if missing or the wrong kind of file
            value = str(value)
        elif spec["type"] == "points":
            if not isinstance(value, list) or len(value) > spec.get("max", 50):
                raise ValueError(f"{name} takes a list of up to {spec.get('max', 50)} [x, y, label] points")
            try:
                value = [[float(p[0]), float(p[1]), 1 if int(p[2]) else 0] for p in value]
            except (TypeError, IndexError, ValueError):
                raise ValueError(f"{name}: each point is [x, y, 1 or 0]")
            if len(value) < spec.get("min", 0):
                raise ValueError(f"{name} needs at least {spec['min']} point(s): click on the image")
        elif spec["type"] in ("text", "choice"):
            value = str(value)
            if len(value) > spec.get("max_length", 5000):
                raise ValueError(f"{name} is too long")
        if "choices" in spec:
            allowed = [c["value"] if isinstance(c, dict) else c for c in spec["choices"]]
            if value not in allowed:
                raise ValueError(f"{name} must be one of the listed choices")
        clean[name] = value
    unknown = set(inputs) - set(tool.get("inputs", {}))
    if unknown:
        raise ValueError(f"unknown inputs: {', '.join(sorted(unknown))}")
    return clean


def submit(tool_id, inputs, who, collection=None, label=None):
    """Queue a run. `collection` groups runs in the gallery (a trial, a batch of title
    screens) and `label` names this run's place in it (the prompt it tried), so the
    gallery can lay a collection out as prompts against models."""
    tool = get(tool_id)
    if not tool:
        raise ValueError(f"no tool {tool_id}")
    params = {"tool": tool_id, "inputs": validate(tool, inputs)}
    for key, value in (("collection", collection), ("label", label)):
        if value:
            if len(str(value)) > 80:
                raise ValueError(f"{key} is too long (80 characters at most)")
            params[key] = str(value).strip()
    heavy = tool.get("heavy", True) or any(params["inputs"].get(name) in values
                                           for name, values in tool.get("heavy_when", {}).items())
    return jobs.submit("tool", params, who, heavy=heavy)


async def _run(job, outdir):
    tool = get(job["params"]["tool"])
    python = SETTINGS["runtimes"].get(tool.get("runtime", "forge"))
    if not python or not Path(python).exists():
        raise RuntimeError(f"runtime {tool.get('runtime')} not found ({python}); set it in forge.json")
    # Library chatter (deprecation warnings, "unauthenticated requests to the HF Hub") is not job news.
    env = {**os.environ, "HF_HUB_VERBOSITY": "error", "TRANSFORMERS_VERBOSITY": "error",
           "HF_HUB_DISABLE_PROGRESS_BARS": "1", "TQDM_DISABLE": "1"}
    proc = await asyncio.create_subprocess_exec(
        python, "-I", "-W", "ignore", str(Path(tool["dir"]) / tool.get("entry", "run.py")),   # -I skips PYTHONWARNINGS
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        cwd=str(outdir), env=env, start_new_session=True)   # one process group with the engine it starts
    children.track(proc.pid, f"tool {tool['id']} (job {job['id']})")
    loop = asyncio.get_running_loop()

    def cancel():
        # Signal the group but leave reaping to asyncio: children.stop() waits with psutil,
        # which reaps our own child, and proc.wait() then never returns (a cancelled job
        # stayed "running" for 13 hours on 2026-11-15). SIGKILL follows if it lingers.
        def signal_group(sig):
            if proc.returncode is None:
                try:
                    os.killpg(proc.pid, sig)
                except (ProcessLookupError, PermissionError):
                    pass
        loop.call_soon_threadsafe(signal_group, signal.SIGTERM)
        loop.call_soon_threadsafe(loop.call_later, 5, signal_group, signal.SIGKILL)
    jobs.on_cancel(job["id"], cancel)
    try:
        return await _follow(proc, job, tool, outdir)
    finally:
        if proc.returncode is None:   # the job was abandoned (server stopping): stop the engine too
            children.stop(proc.pid)
        else:
            children.untrack(proc.pid)


async def _follow(proc, job, tool, outdir):
    inputs = dict(job["params"]["inputs"])
    for name, spec in tool.get("inputs", {}).items():   # image inputs reach run.py as paths
        if spec["type"] in ("image", "audio", "video") and name in inputs:
            inputs[name] = str(uploads.resolve(inputs[name], spec["type"]))
    proc.stdin.write(json.dumps({"inputs": inputs, "outdir": str(outdir)}).encode())
    proc.stdin.close()

    async def follow_stderr():
        async for line in proc.stderr:
            # progress bars redraw with \r: keep only the latest state of the line
            text = line.decode(errors="replace").rstrip().split("\r")[-1].strip()
            if text:
                jobs.log(job, text[-400:])

    stderr_task = asyncio.create_task(follow_stderr())
    stdout = await proc.stdout.read()
    await proc.wait()
    await stderr_task
    if proc.returncode != 0:
        last = job["log"][-1] if job["log"] else "no output"
        raise RuntimeError(f"{last} (exit code {proc.returncode})")
    last = stdout.decode().strip().splitlines()[-1] if stdout.strip() else "{}"
    result = json.loads(last)
    result["files"] = [f for f in result.get("files", []) if (outdir / f).is_file()]
    write_provenance(job, tool, result, outdir)
    return result


def write_provenance(job, tool, result, outdir):
    """<file>.provenance.json beside every output: what made it, from what, under which
    licence. bin/forge-copy carries it along when a file is copied into a project, so
    art and audio in a game can always be traced back to its job."""
    from .config import VERSION
    base = {"made_by": f"ForgeHorde {VERSION}", "job": job["id"], "who": job["who"],
            "made_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": tool["id"], "tool_name": tool["name"],
            "model": tool.get("model"), "licence": tool.get("licence"), "source": tool.get("source"),
            "inputs": job["params"]["inputs"], "result": result.get("data"),
            "collection": job["params"].get("collection"), "label": job["params"].get("label")}
    for name in result["files"]:
        (outdir / f"{name}.provenance.json").write_text(json.dumps(base | {"file": name}, indent=1, ensure_ascii=False))


jobs.register("tool", _run)
