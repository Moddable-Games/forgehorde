"""Which outputs may be used commercially, from how they were made.

A tool's licence text covers every model it offers, and some tools offer models under different
terms (the Image tool's FLUX.2 Klein 4B is Apache 2.0, its 9B non-commercial). So each file is
judged from its own job: the tool, the model picked in its inputs, and, through any job:<id>/<file>
inputs (a reference, a picture to redraw), everything it was made from.

NON_COMMERCIAL lists what is known to be non-commercial (read from each model card; see the tool's
own licence field). Anything else counts as allowed: uploads are the person's own.
"""
import json
import re

from .config import ROOT
from .jobs import JOBS

JOB_FILE = re.compile(r"^job:([\w-]+)/(.+)$")

# tool id -> (None (every run) or {input name: values that use the model}, the model's terms, outputs).
# outputs: "allowed" when the model's own terms say its pictures or sounds may be used commercially
# (the model itself may not be shipped, sold or offered to other people); "check" when our records
# only cover the model.
KLEIN_9B = ("FLUX.2 Klein 9B: FLUX Non-Commercial License v2.1 (read 2026-12-09): outputs may be used "
            "for any purpose (2(d)); the model only on your own machine, never offered to others")
NON_COMMERCIAL = {
    "anima": (None, "Anima: CircleStone Labs Non-Commercial License v1.0", "allowed"),
    "anime-redraw": ({"model": {"anima", "anima-aesthetic"}}, "Anima: CircleStone Labs Non-Commercial License v1.0", "allowed"),
    "rd-flow": (None, "RD Flow 64 Model License 1.0: non-commercial model, images may not train AI", "allowed"),
    "image-models": ({"model": {"flux2-klein-9b"}}, KLEIN_9B, "allowed"),
    "faceset": ({"model": {"flux2-klein-9b", "9b"}}, KLEIN_9B, "allowed"),
    "talking-rig": ({"model": {"flux2-klein-9b", "9b"}}, KLEIN_9B, "allowed"),
    "expressive-speech": ({"model": {"higgs3"}}, "Higgs Audio v3: research and non-commercial licence", "check"),
    "depth-map": ({"model": {"large"}}, "Depth Anything V2 Large: CC BY-NC 4.0", "check"),
    "yue2-song": (None, "YuE2: weights CC BY-NC 4.0; the maker's MODEL_LICENSE (read 2026-12-29) lets individuals "
                  "sell the songs they make, companies need a licence", "check"),
}


def _job(job_id):
    try:
        return json.loads((JOBS / f"{job_id}.json").read_text())
    except (OSError, ValueError):
        return None


def _default(tool, name):
    """A tool's default for an input the run did not send (Faceset's default model is Klein 9B)."""
    try:
        spec = json.loads((ROOT / "tools" / tool / "tool.json").read_text())
        return spec["inputs"][name].get("default")
    except (OSError, ValueError, KeyError):
        return None


def _picked(value, wanted):
    return any(str(v) in wanted for v in (value if isinstance(value, list) else [value]))


def judge(ref, seen=None):
    """[(reason, job id, outputs)] for every non-commercial model behind an upload id or
    job:<id>/<file>; empty when nothing known is non-commercial."""
    seen = seen if seen is not None else set()
    m = JOB_FILE.match(str(ref or ""))
    if not m or m.group(1) in seen:
        return []
    job_id = m.group(1)
    seen.add(job_id)
    job = _job(job_id)
    if not job:
        return []
    params = job.get("params") or {}
    inputs = params.get("inputs") or {}
    found = []
    rule = NON_COMMERCIAL.get(params.get("tool"))
    if rule:
        when, why, outputs = rule
        if when is None or any(_picked(inputs[k] if k in inputs else _default(params.get("tool"), k), v)
                               for k, v in when.items()):
            found.append((why, job_id, outputs))
    made_from = list(inputs.values()) + list((job.get("result") or {}).get("sources") or [])   # a kept design's pictures
    for v in made_from:   # what it was made from
        for item in (v if isinstance(v, list) else [v]):
            if isinstance(item, str) and item.startswith("job:"):
                found += judge(item, seen)
    return found


def report(refs):
    """Notes for an export: one line per non-commercial source, naming why."""
    lines, done = [], set()
    for ref in refs:
        for why, job_id, outputs in judge(ref):
            if (ref, why) not in done:
                done.add((ref, why))
                lines.append({"source": ref, "job": job_id, "why": why, "outputs": outputs})
    return lines
