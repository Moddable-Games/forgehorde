"""Uploaded files for tools that take an image.

An upload is stored once in data/uploads/<id>.<ext> and named by its id in a
tool's inputs. A tool can also take a file another job made, as
"job:<job id>/<file>", so tools chain (cut out an image a model drew).
Only images are accepted, checked by their first bytes, not their name.
"""
import re
import uuid
from pathlib import Path

from .config import DATA

UPLOADS = DATA / "uploads"
MAX_BYTES = 25_000_000
ID = re.compile(r"^[0-9a-f]{32}\.(png|jpg|webp|gif)$")
JOB_FILE = re.compile(r"^job:([0-9]{8}-[0-9]{6}-[0-9a-f]{6})/([A-Za-z0-9._/-]+)$")   # files may sit in sub-folders


def _kind(data: bytes):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return None


def save(data: bytes):
    if len(data) > MAX_BYTES:
        raise ValueError(f"file too large ({len(data) / 1e6:.1f} MB; the limit is {MAX_BYTES / 1e6:.0f} MB)")
    kind = _kind(data)
    if not kind:
        raise ValueError("not an image ForgeHorde accepts (PNG, JPEG, WebP or GIF)")
    UPLOADS.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{kind}"
    (UPLOADS / name).write_bytes(data)
    return {"id": name, "bytes": len(data), "type": kind}


def resolve(ref: str) -> Path:
    """An upload id or job:<id>/<file> -> the file's path, or ValueError."""
    from .jobs import OUTPUTS
    ref = str(ref)
    if ID.match(ref):
        path = UPLOADS / ref
    elif m := JOB_FILE.match(ref):
        from .jobs import output_path
        path = output_path(m.group(1), m.group(2)) or OUTPUTS / "missing"
    else:
        raise ValueError("an image input takes an upload id (POST /api/uploads) or job:<job id>/<file>")
    if not path.is_file():
        raise ValueError(f"no image at {ref}")
    with path.open("rb") as f:
        if not _kind(f.read(16)):
            raise ValueError(f"{ref} is not an image")
    return path
