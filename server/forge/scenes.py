"""Scenes: the Scene editor's documents (Edit section), three.js's own editor in a sandboxed
frame (server/forge/scene_editor.py), shared with agents through the REST API.

One JSON file per scene in data/scenes/<id>.json:
    {"id", "name",
     "project": {...},         the editor's own project JSON (editor.toJSON(): scene, camera,
                               scripts, history), without our lighting (kept apart below)
     "lighting": {"environment": "none" | "room" | "<hdri id>", "background": bool,
                  "blur": 0..1, "intensity": 0..10, "exposure": 0.1..4,
                  "ground": "none" | "shadow" (contact shadows) | "floor" (the HDR's floor, HDRs only)},
     "updated", "by", "rev"}
The editor's project holds HDR lighting as raw numbers (tens of MB for a 2k picture), so the
lighting is a name here and the frame loads the HDR itself. Saving passes the rev it was based
on; an older one is refused (409), as for sprites.

A scene kept in the Gallery (publish) is a finished job of the "scene-editor" tool: a picture
(PNG) and/or the scene as a GLB, both made in the frame.
"""
import json
import re
import time
import uuid

from .config import DATA, ROOT

STORE = DATA / "scenes"
STORE.mkdir(parents=True, exist_ok=True)
ID = re.compile(r"^[a-z0-9-]{4,40}$")
HDRI = ROOT / "plugins" / "three" / "installed" / "hdri"
MAX_BYTES = 200_000_000   # a project with embedded textures is big; a 200 MB one is a mistake


class Conflict(Exception):
    def __init__(self, stored):
        super().__init__("changed since you opened it")
        self.stored = stored


def _path(sid):
    if not ID.match(sid or ""):
        raise ValueError("bad scene id")
    return STORE / f"{sid}.json"


def lighting_choices():
    """[{id, label, source, licence}]: "none", "room" (three.js's RoomEnvironment) and the
    installed Poly Haven HDRIs (plugins/three/hdri.py)."""
    out = [{"id": "none", "label": "No lighting from the surroundings"},
           {"id": "room", "label": "Room (three.js, soft studio)"}]
    listed = HDRI / "hdri.json"
    if listed.exists():
        for item in json.loads(listed.read_text())["items"]:
            if (HDRI / f"{item['id']}.hdr").exists():
                out.append(item | {"label": f"{item['label']} (Poly Haven)"})
    return out


def listing():
    out = []
    for p in STORE.glob("*.json"):
        d = json.loads(p.read_text())
        objects = len(((d.get("project") or {}).get("scene") or {}).get("object", {}).get("children") or [])
        out.append({k: d.get(k) for k in ("id", "name", "updated", "by", "rev")} | {"objects": objects})
    return sorted(out, key=lambda d: -(d["updated"] or 0))


def get(sid):
    p = _path(sid)
    return json.loads(p.read_text()) if p.exists() else None


def _lighting(raw):
    raw = raw or {}
    known = {c["id"] for c in lighting_choices()}
    env = str(raw.get("environment") or "room")
    if env not in known:
        raise ValueError(f"lighting.environment is one of {sorted(known)}")
    num = lambda k, lo, hi, d: min(hi, max(lo, float(raw.get(k, d))))
    return {"environment": env, "background": bool(raw.get("background", env not in ("none", "room"))),
            "blur": num("blur", 0, 1, 0), "intensity": num("intensity", 0, 10, 1), "exposure": num("exposure", 0.1, 4, 1),
            "ground": raw.get("ground") if raw.get("ground") in ("none", "shadow", "floor") else "none"}


def save(doc, who, base_rev=None):
    """Create (no id) or replace a scene; a base_rev older than stored raises Conflict."""
    project = doc.get("project")
    if project is not None and not (isinstance(project, dict) and isinstance(project.get("scene"), dict)):
        raise ValueError("project is the editor's project JSON (with a scene)")
    sid = doc.get("id") or uuid.uuid4().hex[:12]
    stored = get(sid) if doc.get("id") else None
    if stored and base_rev is not None and int(base_rev) != stored.get("rev", 0):
        raise Conflict(stored)
    out = {"id": sid, "name": (doc.get("name") or "Untitled scene")[:80],
           "project": project if project is not None else (stored or {}).get("project"),
           "lighting": _lighting(doc.get("lighting") or (stored or {}).get("lighting")),
           "updated": round(time.time(), 3), "by": who, "rev": (stored or {}).get("rev", 0) + 1}
    text = json.dumps(out)
    if len(text) > MAX_BYTES:
        raise ValueError(f"the scene is {len(text) / 1e6:.0f} MB; at most {MAX_BYTES // 1_000_000} MB")
    tmp = _path(sid).with_suffix(".tmp")
    tmp.write_text(text)
    tmp.replace(_path(sid))
    return out


def delete(sid):
    p = _path(sid)
    if p.exists():
        p.unlink()
        return True
    return False


def publish(sid, picture, model, who):
    """The scene into the Gallery: a PNG picture and/or a GLB, both made in the editor's frame."""
    from . import renders
    doc = get(sid)
    if not doc:
        raise ValueError("no such scene")
    if picture and not picture.startswith(b"\x89PNG"):
        raise ValueError("the picture is a PNG")
    if model and not model.startswith(b"glTF"):
        raise ValueError("the model is a GLB")
    if not picture and not model:
        raise ValueError("send a picture, a model or both")
    stem = renders.stem(doc["name"], "scene")
    first, data = (f"{stem}.png", picture) if picture else (f"{stem}.glb", model)
    extra = {f"{stem}.glb": model} if picture and model else None
    return renders.keep("scene-editor", doc["name"], first, data, None, None,
                        {"scene": sid, "rev": doc.get("rev")},
                        {"scene": sid, "rev": doc.get("rev"), "lighting": doc.get("lighting")},
                        who, "Scenes", extra=extra)
