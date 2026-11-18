"""LMMS on this machine: where it is, where its samples live, reading and writing
projects, and rendering them with LMMS itself (headless).

Bringing a project into the Audio editor is lmms_import.py, writing a song back out as
an LMMS project is lmms_export.py, and the effects both share are lmms_effects.py.

Sample folders, searched in this order (GET /api/lmms/folders lists them):
  - folders added in ForgeHorde (the Audio editor's "Sample folders", data/lmms-folders.json)
  - settings "lmms": {"sample_dirs": [...]} in forge.json
  - LMMS's own settings (~/.lmmsrc.xml): its working folder's samples, soundfonts, GIG
  - LMMS's factory samples (beside the LMMS program)
A sample a project names by a relative path is looked for under each folder in turn;
failing that, by its file name anywhere in them (samples moved between folders).
LMMS keys are MIDI - 12; LMMS counts 48 ticks to a beat (192 to a 4/4 bar).
"""
import json
import os
import subprocess
import tempfile
import threading
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

from .config import DATA, SETTINGS

TICKS = 48
BAR = 192
SOUND_EXT = (".wav", ".ogg", ".flac", ".mp3")
READABLE_EXT = SOUND_EXT + (".ds",)          # .ds: LMMS drum-synth kits, played by rendering
FOLDERS = DATA / "lmms-folders.json"
PROJECTS = DATA / "lmms-projects"           # original project XML of imported songs, by hash
PROJECTS.mkdir(parents=True, exist_ok=True)
LOCK = threading.Lock()                     # one LMMS render at a time (heavy jobs never overlap)
_index = {"key": None, "files": {}}
ALLOWED = [Path("~/Documents/lmms").expanduser(), Path("/Applications/MAMP/htdocs"), Path("~/Desktop").expanduser(),
           Path("~/Downloads").expanduser()]   # where agents may name projects on disk


def binary():
    """The LMMS program (settings lmms.binary, else the macOS app or lmms on PATH)."""
    own = (SETTINGS.get("lmms") or {}).get("binary")
    for p in [own, "/Applications/LMMS.app/Contents/MacOS/lmms", "/usr/bin/lmms", "/usr/local/bin/lmms"]:
        if p and Path(p).expanduser().exists():
            return str(Path(p).expanduser())
    return None


def lmmsrc():
    """LMMS's own folder settings from ~/.lmmsrc.xml: {workingdir, sf2dir, gigdir, laddir, vstdir}."""
    p = Path((SETTINGS.get("lmms") or {}).get("lmmsrc", "~/.lmmsrc.xml")).expanduser()
    try:
        paths = ET.parse(p).getroot().find("paths")
        return {k: v for k, v in (paths.attrib if paths is not None else {}).items() if v and not v.startswith("data:")}
    except (OSError, ET.ParseError):
        return {}


def factory_dir():
    exe = binary()
    if not exe:
        return None
    for cand in [Path(exe).parent.parent / "share/lmms/samples", Path("/usr/share/lmms/samples")]:
        if cand.is_dir():
            return cand.resolve()
    return None


def _added():
    try:
        return json.loads(FOLDERS.read_text())
    except (OSError, ValueError):
        return []


def folders():
    """Every sample folder searched, in order: [{path, from, removable}]."""
    rc = lmmsrc()
    out, seen = [], set()

    def add(p, origin, removable=False):
        if not p:
            return
        p = Path(p).expanduser()
        if p.is_dir() and str(p.resolve()) not in seen:
            seen.add(str(p.resolve()))
            out.append({"path": str(p.resolve()), "from": origin, "removable": removable})
    for p in _added():
        add(p, "added in ForgeHorde", True)
    for p in (SETTINGS.get("lmms") or {}).get("sample_dirs", []):
        add(p, "ForgeHorde settings (forge.json)")
    if rc.get("workingdir"):
        add(Path(rc["workingdir"]) / "samples", "LMMS settings: working folder samples")
        add(rc["workingdir"], "LMMS settings: working folder")
    add(rc.get("sf2dir"), "LMMS settings: soundfonts")
    add(rc.get("gigdir"), "LMMS settings: GIG")
    add(factory_dir(), "LMMS factory samples")
    add("~/Documents/lmms/samples", "LMMS default samples folder")
    return out


def add_folder(path):
    p = Path(path).expanduser().resolve()
    if not p.is_dir():
        raise ValueError("no such folder")
    added = [x for x in _added() if Path(x).resolve() != p]
    FOLDERS.write_text(json.dumps([str(p), *added]))
    _index["key"] = None


def remove_folder(path):
    FOLDERS.write_text(json.dumps([x for x in _added() if Path(x).resolve() != Path(path).resolve()]))
    _index["key"] = None


def _by_name():
    """File name (lower case) -> paths, over every sample folder (rebuilt when they change)."""
    roots = [f["path"] for f in folders()]
    if _index["key"] != roots:
        files = {}
        count = 0
        for root in roots:
            for dirpath, dirnames, names in os.walk(root):
                dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "torrents"]
                for n in names:
                    if n.lower().endswith(READABLE_EXT):
                        files.setdefault(n.lower(), []).append(os.path.join(dirpath, n))
                        count += 1
                if count > 300000:
                    break
        _index.update(key=roots, files=files)
    return _index["files"]


def _readable(p):
    """True when this process can open the file (macOS refuses some folders, such as the
    Desktop, to programs it has not been allowed to read them)."""
    try:
        with open(p, "rb") as f:
            f.read(1)
        return True
    except OSError:
        return False


def find_sample(src, extra_dirs=()):
    """A sample a project names, as a Path on this machine that can be read, or None.
    Absolute paths are used as they are (under the home folder, /Applications or
    /Volumes); relative ones are looked for in each sample folder, then by file name."""
    p = _find_sample(src, extra_dirs)
    return p if p is not None and _readable(p) else None


def _find_sample(src, extra_dirs=()):
    if not src:
        return None
    p = Path(src).expanduser()
    if p.is_absolute():
        ok = p.suffix.lower() in READABLE_EXT and p.is_file() and any(
            str(p.resolve()).startswith(str(r)) for r in (Path.home().resolve(), Path("/Applications"), Path("/Volumes")))
        if ok:
            return p.resolve()
    else:
        for root in [*extra_dirs, *(f["path"] for f in folders())]:
            cand = Path(root) / src
            if cand.is_file() and cand.suffix.lower() in READABLE_EXT:
                return cand.resolve()
    hits = _by_name().get(Path(src).name.lower())
    return Path(hits[0]) if hits else None


# ---- projects ---------------------------------------------------------------------------

def read_project(data: bytes):
    """The project's XML root from .mmp bytes, or .mmpz (Qt's qCompress: 4-byte length, then zlib)."""
    text = data.lstrip()
    if not text.startswith(b"<"):
        text = zlib.decompress(data[4:])
    root = ET.fromstring(text)
    if root.tag != "lmms-project":
        raise ValueError("not an LMMS project")
    return root


def write_project(root) -> bytes:
    ET.indent(root, " ")
    return b'<?xml version="1.0"?>\n<!DOCTYPE lmms-project>\n' + ET.tostring(root, encoding="utf-8")


def keep_project(root):
    """The original project stored by content (for writing it back later); its key."""
    import hashlib
    data = ET.tostring(root, encoding="utf-8")
    key = hashlib.sha1(data).hexdigest()[:16]
    path = PROJECTS / f"{key}.xml"
    if not path.exists():
        path.write_bytes(data)
    return key


def stored_project(key):
    if not key or not all(c in "0123456789abcdef" for c in key):
        return None
    path = PROJECTS / f"{key}.xml"
    return ET.fromstring(path.read_bytes()) if path.exists() else None


def render(project: bytes, timeout=1800):
    """WAV bytes (16-bit, 44.1 kHz) of a project rendered by LMMS. One render at a time."""
    exe = binary()
    if not exe:
        raise ValueError("LMMS is not installed here (settings lmms.binary)")
    from .renders import ffmpeg
    with LOCK, tempfile.TemporaryDirectory() as tmp:
        mmp, raw, pcm = Path(tmp, "song.mmp"), Path(tmp, "raw.wav"), Path(tmp, "out.wav")
        mmp.write_bytes(project)
        done = subprocess.run([exe, "render", str(mmp), "--format", "wav", "--output", str(raw)],
                              capture_output=True, timeout=timeout)
        if done.returncode != 0 or not raw.exists():
            raise ValueError("LMMS could not render the project: " + done.stderr.decode(errors="replace")[-300:])
        subprocess.run([ffmpeg() or "ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-ac", "2", "-ar", "44100",
                        "-sample_fmt", "s16", str(pcm)], check=True)
        return pcm.read_bytes()


def convert(data, name):
    """(song, warnings, missing) from an LMMS project's bytes (see lmms_import)."""
    from . import lmms_import
    return lmms_import.convert(data, name)
