"""Where a Gallery file is used, so it is never deleted from under something that needs it.

Everything in ForgeHorde points at a tool's output the same way, `job:<job id>/<file>`:
saved designs, sprites, songs and films (the Studio editors), People and Places media and
portraits, and other jobs' inputs (a picture used as a reference). One pass over those
stores finds every use; Curate refuses to delete a file that has one.

What this cannot see: an editor open in a browser with unsaved changes, and projects
outside ForgeHorde that keep job ids of their own.
"""
import json
import re

from .config import DATA

# store folder -> what one of its files is called on screen
STORES = {"designs": "design", "sprites": "sprite", "songs": "song", "films": "film",
          "cast": "person", "places": "place", "scripts": "script"}
REF = re.compile(r"job:(\d{8}-\d{6}-[0-9a-f]{6})/([^\"'\s]+)")


def _refs(text):
    return {f"{j}/{f}" for j, f in REF.findall(text)}


def uses(keys):
    """{"<job>/<file>": ["design “Issue 1”", "job 2026... (label)", ...]} for the keys in use."""
    want = set(keys)
    found = {}
    if not want:
        return found

    def note(hits, where):
        for k in hits & want:
            found.setdefault(k, []).append(where)

    for folder, noun in STORES.items():
        for path in sorted((DATA / folder).glob("*.json")):
            text = path.read_text(errors="replace")
            hits = _refs(text)
            if hits & want:
                try:
                    name = json.loads(text).get("name") or path.stem
                except ValueError:
                    name = path.stem
                note(hits, f"{noun} “{name}”")
    for path in sorted((DATA / "jobs").glob("*.json")):
        text = path.read_text(errors="replace")
        if "job:" not in text:
            continue
        try:
            job = json.loads(text)
        except ValueError:
            continue
        hits = _refs(json.dumps((job.get("params") or {}).get("inputs") or {}))
        hits = {k for k in hits if not k.startswith(job.get("id", "") + "/")}   # its own files are not a use
        if hits & want and job.get("status") not in ("failed", "error", "cancelled"):
            label = (job.get("params") or {}).get("label") or (job.get("params") or {}).get("tool", "")
            state = "" if job.get("status") == "done" else f", {job.get('status')}"
            note(hits, f"input to job {job.get('id')} ({label}{state})")
    return found
