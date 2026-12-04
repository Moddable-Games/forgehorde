"""Uploaded files for tools that take an image, a sound, a video or a 3D model.

An upload is stored once in data/uploads/<id>.<ext> and named by its id in a
tool's inputs. A tool can also take a file another job made, as
"job:<job id>/<file>", so tools chain (cut out an image a model drew).
Only images, sounds, videos (MP4, WebM) and 3D models (binary glTF, .glb) are accepted, checked by
their first bytes, not their name.
"""
import re
import uuid
from pathlib import Path

from .config import DATA

UPLOADS = DATA / "uploads"
MAX_BYTES = 25_000_000          # images
MAX_AUDIO_BYTES = 120_000_000   # a few minutes of WAV
IMAGES = ("png", "jpg", "webp", "gif")
SOUNDS = ("wav", "mp3", "flac", "ogg")
VIDEOS = ("mp4", "webm")
MODELS = ("glb",)
FAMILIES = {"image": IMAGES, "audio": SOUNDS, "video": VIDEOS, "model": MODELS}
ID = re.compile(r"^[0-9a-f]{32}\.(png|jpg|webp|gif|wav|mp3|flac|ogg|mp4|webm|glb)$")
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
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data[:4] == b"fLaC":
        return "flac"
    if data[4:8] == b"ftyp":
        return "mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    if data[:4] == b"glTF":
        return "glb"
    if data[:4] == b"OggS":
        return "ogg"
    if data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0):   # tag or frame sync
        return "mp3"
    return None


def save(data: bytes):
    kind = _kind(data)
    if not kind:
        raise ValueError("not a file ForgeHorde accepts (PNG, JPEG, WebP or GIF; WAV, MP3, FLAC or Ogg; MP4 or WebM; GLB)")
    limit = MAX_AUDIO_BYTES if kind in SOUNDS + VIDEOS + MODELS else MAX_BYTES
    if len(data) > limit:
        raise ValueError(f"file too large ({len(data) / 1e6:.1f} MB; the limit is {limit / 1e6:.0f} MB)")
    UPLOADS.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{kind}"
    (UPLOADS / name).write_bytes(data)
    return {"id": name, "bytes": len(data), "type": kind}


def resolve(ref: str, family: str = "image") -> Path:
    """An upload id or job:<id>/<file> -> the file's path, or ValueError.
    `family` is "image", "audio", "video" or "model": the file's first bytes must match it."""
    from .jobs import OUTPUTS
    ref = str(ref)
    if ID.match(ref):
        path = UPLOADS / ref
    elif m := JOB_FILE.match(ref):
        from .jobs import output_path
        path = output_path(m.group(1), m.group(2)) or OUTPUTS / "missing"
    else:
        raise ValueError(f"an {family} input takes an upload id (POST /api/uploads) or job:<job id>/<file>")
    if not path.is_file():
        raise ValueError(f"no file at {ref}")
    with path.open("rb") as f:
        kind = _kind(f.read(16))
    if kind not in FAMILIES[family]:
        raise ValueError(f"{ref} is not {'an' if family == 'image' else 'a'} {({'audio': 'sound', 'model': '3D model (GLB)'}).get(family, family)}")
    return path
