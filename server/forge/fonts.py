"""Fonts for the Design editor: every TrueType or OpenType font on this machine, named by
its PostScript name (the name PDF and PSD files use too, so a font carries across).

Looked for in ForgeHorde's own fonts/ (WOFF2, unpacked to TrueType so a PDF embeds them as
real text), data/fonts (fonts you add), ~/Library/Fonts, /Library/Fonts and the system's
fonts. Collections (.ttc) are split into single fonts on first use, so the browser and
the server load the same file. The index is kept in data/fonts-index.json and rebuilt for
files that changed.

A font whose licence forbids embedding (OS/2 fsType "restricted") is listed with
embed: false: it draws on screen, and the editor warns before a PDF uses it.
"""
import json
import threading
from pathlib import Path

from .config import DATA

ROOT = Path(__file__).resolve().parents[2]
CACHE = DATA / "fonts-cache"
USER = DATA / "fonts"
INDEX = DATA / "fonts-index.json"
FOLDERS = [(ROOT / "fonts", "forge"), (USER, "added"), (Path.home() / "Library/Fonts", "yours"),
           (Path("/Library/Fonts"), "machine"), (Path("/System/Library/Fonts/Supplemental"), "system"),
           (Path("/System/Library/Fonts"), "system")]
SUFFIXES = (".ttf", ".otf", ".ttc", ".woff2")
_lock = threading.Lock()
_fonts = None
_faces = {}


def _names(font):
    name = font["name"]
    def pick(i):
        n = name.getName(i, 3, 1, 0x409) or name.getName(i, 1, 0, 0) or name.getName(i, 3, 1)
        return str(n) if n else None
    os2 = font["OS/2"] if "OS/2" in font else None
    fstype = os2.fsType if os2 is not None else 0
    return {"ps": pick(6), "family": pick(16) or pick(1), "style": pick(17) or pick(2) or "Regular",
            "weight": os2.usWeightClass if os2 is not None else 400,
            "italic": bool(os2 and os2.fsSelection & 1),
            "embed": not (fstype & 0x000F) == 0x0002, "variable": "fvar" in font}


def _scan_file(path, source):
    from fontTools.ttLib import TTCollection, TTFont
    out = []
    try:
        if path.suffix == ".ttc":
            for i, font in enumerate(TTCollection(str(path), lazy=True).fonts):
                out.append(_names(font) | {"file": str(path), "index": i})
        else:
            out.append(_names(TTFont(str(path), lazy=True)) | {"file": str(path), "index": 0})
    except Exception:
        return []
    return [f | {"source": source} for f in out if f["ps"] and f["family"]]


def _build():
    old = json.loads(INDEX.read_text()) if INDEX.exists() else {}
    files, seen = {}, {}
    for folder, source in FOLDERS:
        if not folder.is_dir():
            continue
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() not in SUFFIXES:
                continue
            key = str(path)
            mtime = path.stat().st_mtime
            entry = old.get(key)
            if not entry or entry["mtime"] != mtime:
                entry = {"mtime": mtime, "fonts": _scan_file(path, source)}
            files[key] = entry
            for f in entry["fonts"]:
                seen.setdefault(f["ps"], f)        # the first folder wins (ours, then yours, then the system's)
    INDEX.write_text(json.dumps(files))
    return seen


def all_fonts():
    """{PostScript name: font}, built on first use."""
    global _fonts
    with _lock:
        if _fonts is None:
            _fonts = _build()
        return _fonts


def refresh():
    global _fonts
    with _lock:
        _fonts = None
    return all_fonts()


def listing():
    """Every font, by family, for the editor's font menu."""
    return sorted(({k: f[k] for k in ("ps", "family", "style", "weight", "italic", "embed", "source")}
                   for f in all_fonts().values()), key=lambda f: (f["family"].lower(), f["italic"], f["weight"]))


def find(ps):
    f = all_fonts().get(ps)
    if not f:
        raise ValueError(f"no font named {ps!r} on this machine")
    return f


def file_for(ps):
    """A single-font TrueType or OpenType file for the font: the font's own file, or one
    unpacked from a collection or a WOFF2, or a variable font made static, into the cache."""
    f = find(ps)
    path = Path(f["file"])
    if path.suffix in (".ttf", ".otf") and not f.get("variable"):
        return path
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / f"{ps}.ttf"
    if not out.exists() or out.stat().st_mtime < path.stat().st_mtime:
        from fontTools.ttLib import TTCollection, TTFont
        font = TTCollection(str(path)).fonts[f["index"]] if path.suffix == ".ttc" else TTFont(str(path))
        font.flavor = None
        if "fvar" in font:
            # a variable font at its named style's position: PDF embeds static fonts as
            # real TrueType, variable ones only as glyph drawings (Type 3)
            from fontTools.varLib import instancer
            axes = {a.axisTag: a.defaultValue for a in font["fvar"].axes}
            for inst in font["fvar"].instances:
                if str(font["name"].getDebugName(inst.postscriptNameID) or "") == ps:
                    axes = dict(inst.coordinates)
            font = instancer.instantiateVariableFont(font, axes, updateFontNames=False)
        tmp = out.with_suffix(".tmp")
        font.save(str(tmp))
        tmp.replace(out)
    return out


def typeface(ps):
    """A skia Typeface for the font (cached)."""
    import skia
    if ps not in _faces:
        face = skia.Typeface.MakeFromFile(str(file_for(ps)))
        if face is None:
            raise ValueError(f"skia cannot read the font {ps!r}")
        _faces[ps] = face
    return _faces[ps]


DEFAULT = "InstrumentSans-Regular"
