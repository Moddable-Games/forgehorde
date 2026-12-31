"""ISF plug-ins (plugins/isf/<pack>/*.fs): the effects the Video and Design editors draw in
the browser. Read from disk on every listing, so a pack dropped in shows up without a
restart. See plugins/README.md."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "plugins" / "isf"
NAME = re.compile(r"^[A-Za-z0-9 _.+()-]{1,80}$")


def _header(text):
    """The JSON header of an ISF file (its first /* ... */ comment), or None."""
    m = re.match(r"\s*/\*(.*?)\*/", text, re.S)
    if not m:
        return None
    try:
        return json.loads(re.sub(r",(\s*[}\]])", r"\1", m.group(1)))   # a few files carry trailing commas
    except ValueError:
        return None


def listing():
    out = []
    for pack_dir in sorted(p for p in ROOT.iterdir() if p.is_dir()) if ROOT.exists() else []:
        meta = {}
        if (pack_dir / "pack.json").exists():
            meta = json.loads((pack_dir / "pack.json").read_text())
        skip = json.loads((pack_dir / "browser.json").read_text()).get("skip", {}) if (pack_dir / "browser.json").exists() else {}
        for fs in sorted(pack_dir.glob("*.fs")):
            if fs.stem in skip:   # known not to run in the browser (plugins/isf/check.js)
                continue
            h = _header(fs.read_text(errors="replace"))
            if h is None:
                continue
            inputs = h.get("INPUTS") or []
            names = {i.get("NAME") for i in inputs}
            out.append({
                "id": f"{pack_dir.name}/{fs.stem}", "name": fs.stem, "pack": meta.get("name") or pack_dir.name,
                "author": meta.get("author") or h.get("CREDIT", ""), "licence": meta.get("licence", ""),
                "source": meta.get("source", ""), "description": h.get("DESCRIPTION", ""),
                "categories": h.get("CATEGORIES") or [], "inputs": inputs,
                # filter: changes what lies under it; transition: from one picture to another
                # over "progress"; generator: makes its own picture
                "kind": "transition" if {"startImage", "endImage", "progress"} <= names
                        else "filter" if "inputImage" in names else "generator",
                "filter": "inputImage" in names,
                # feedback effects build up over many frames: fine in video, blank on a still
                "persistent": any(p.get("PERSISTENT") for p in h.get("PASSES") or [] if isinstance(p, dict)),
                "audio": any(i.get("TYPE") in ("audio", "audioFFT") for i in inputs),   # listens to the film's sound (js/fx/sound.js): Video editor only
                "imports": {k: v.get("PATH") for k, v in (h.get("IMPORTED") or {}).items() if isinstance(v, dict)},
                "vertex": fs.with_suffix(".vs").exists(),
                # "300 es": a WebGL2 shader (uResolution, uTime), drawn by isf.js's own runner
                "glsl": h.get("GLSL") or None, "set": h.get("SET") or {},
            })
    return out


def file(pack, name, ext):
    """The text of one plug-in file, or ValueError."""
    if ext not in ("fs", "vs", "png", "jpg") or not NAME.match(pack) or not NAME.match(name) or ".." in pack + name:
        raise ValueError("no such plug-in")
    p = ROOT / pack / f"{name}.{ext}"
    if not p.is_file():
        raise ValueError("no such plug-in")
    return p.read_bytes() if ext in ("png", "jpg") else p.read_text(errors="replace")
