"""Drum banks for the Audio editor's drum machine, from the sample folders ForgeHorde already
searches (lmms.folders(): LMMS's factory samples and your own sample library).

A bank is a set of one-shot drum sounds sorted by role (kick, snare, clap, closed and open
hat, low and high tom, ride, plus rim and percussion), with a default pick per role, so a
kit fills its eight slots from it in one go, and any slot can take any sound in the bank.

  - LMMS's factory drums (share/lmms/samples/drums) as four hand-picked kits, each offering
    the whole folder for its slots.
  - Every pack (a folder directly under one of your sample folders, `torrents` skipped: no
    licence) that has at least a kick, a snare and a hat, found by file name. Loops and
    long files are left out (a one-shot is a WAV of at most 4 s, or a small Ogg/FLAC/MP3).

Sounds reach the browser as uploads (named by their bytes, so loading a bank twice makes no
copies): load() returns {key: "upload:<id>"}.
"""
import hashlib
import os
import re
import wave
from pathlib import Path

from . import lmms, uploads

ROLES = ("kick", "snare", "clap", "hat", "openhat", "tomlow", "tomhigh", "ride", "rim", "perc")
ROLE_NAMES = {"kick": "Kick", "snare": "Snare", "clap": "Clap", "hat": "Closed hat", "openhat": "Open hat",
              "tomlow": "Low tom", "tomhigh": "High tom", "ride": "Ride / crash", "rim": "Rim / stick", "perc": "Percussion"}
NEEDED = ("kick", "snare", "hat")
SOUND_EXT = (".wav", ".ogg", ".flac", ".mp3")
MAX_SECONDS = 4.0
MAX_COMPRESSED = 600_000          # bytes: an Ogg/FLAC/MP3 one-shot (no header read for these)
PER_ROLE = 16                     # choices kept per role and bank
PER_PACK = 2000                   # files looked at per pack

# Tested in order: the first that matches the file's name (words split at any non-letter) wins.
PATTERNS = [
    ("openhat", r"\bopen(ed)? ?hi ?hat|\bhi ?hat ?open|\bopen ?hat|\bohh?\b|\bhh ?o(pen)?\b|\bopened\b"),
    ("hat", r"\bhi ?hat|\bhh\b|\bchh?\b|\bhats?\b|closed"),
    ("kick", r"\bkick|\bkik\b|\bbd\b|bass ?drum"),
    ("snare", r"\bsnare|\bsnr\b|\bsd\b|\bsn\b"),
    ("clap", r"\bclaps?\b|\bcp\b"),
    ("tomlow", r"\b(low|lo|floor) ?tom|\btom ?(low|lo|floor)"),
    ("tomhigh", r"\b(high|hi|mid|rack) ?tom|\btom ?(high|hi|mid)"),
    ("tom", r"\btoms?\b|\btom ?\d"),
    ("ride", r"\bride|\bcrash|\bcymbal|\bcym\b|\bsplash|\bchina\b"),
    ("rim", r"\brim|side ?stick|\bstick\b"),
    ("perc", r"\bperc|\bshaker|\bcowbell|\bconga|\bbongo|\bwood|\btamb|\bclave|\bclav\b|\bguiro|\bcabasa"),
]
LOOPISH = re.compile(r"\bloops?\b|\bbpm\b|\d{2,3} ?bpm|\bfill|\bbreak|\bgroove|\bbeat\b|\bsequence|\bseq\b|\broll\b")

# LMMS's factory drums: four kits by hand (file names in share/lmms/samples/drums, LMMS 1.2.2)
LMMS_KITS = {
    "Standard": {"kick": "kick01", "snare": "snare01", "clap": "clap01", "hat": "hihat_closed01", "openhat": "hihat_opened01",
                 "tomlow": "tom_low01", "tomhigh": "tom_hi01", "ride": "ride01", "rim": "rim01", "perc": "shaker01"},
    "Acoustic": {"kick": "bassdrum_acoustic01", "snare": "snare_acoustic01", "clap": "clap02", "hat": "hihat_closed02",
                 "openhat": "hihat_opened02", "tomlow": "tom_low01", "tomhigh": "tom_mid01", "ride": "crash01",
                 "rim": "sidestick01", "perc": "wood01"},
    "Hip-hop": {"kick": "kick_hiphop01", "snare": "snare_hiphop01", "clap": "clap03", "hat": "hihat_closed03",
                "openhat": "hihat_opened03", "tomlow": "tom02", "tomhigh": "tom03", "ride": "ride02", "rim": "snare_rim01",
                "perc": "shaker02"},
    "Electro": {"kick": "kick_hard01", "snare": "snare_electro01", "clap": "clap04", "hat": "hihat_closed04",
                "openhat": "hihat_opened01", "tomlow": "zap01", "tomhigh": "zap02", "ride": "crash02", "rim": "nasty_rim01",
                "perc": "zap03"},
}

_cache = {"key": None, "banks": [], "paths": {}}


def _words(text):
    """Lower case, words split at any non-letter and between letters and digits (clap01 -> clap 01)."""
    text = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", text.lower())
    return " " + re.sub(r"[^a-z0-9]+", " ", text) + " "


def role_of(path):
    """The drum a file is, from its name (its folder's name when the file's says nothing), or None."""
    for text in (_words(path.stem), _words(path.parent.name)):
        if LOOPISH.search(text):
            return None
        for role, pattern in PATTERNS:
            if re.search(pattern, text):
                return role
    return None


def _one_shot(path):
    try:
        if path.suffix.lower() == ".wav":
            with wave.open(str(path)) as w:
                return w.getnframes() / max(1, w.getframerate()) <= MAX_SECONDS
        return path.stat().st_size <= MAX_COMPRESSED
    except (OSError, wave.Error, EOFError):
        return False


def _key(path):
    return hashlib.sha1(str(path).encode()).hexdigest()[:16]


def _sort(paths):
    """Plainer names first (kick01 before kick_distorted07), then by name."""
    return sorted(paths, key=lambda p: (len(p.stem), p.stem.lower()))


def _bank(bank_id, name, origin, found, picks=None):
    """found: role -> [Path]; the tom catch-all fills low and high toms where they are missing."""
    toms = _sort(found.pop("tom", []))
    for role in ("tomlow", "tomhigh"):
        if not found.get(role) and toms:
            found[role] = toms[:]
            toms = toms[1:] or toms
    sounds = {}
    for role in ROLES:
        files = _sort(found.get(role, []))[:PER_ROLE]
        if files:
            sounds[role] = [{"key": _key(p), "name": p.stem} for p in files]
            for p in files:
                _cache["paths"][_key(p)] = p
    default = {}
    for role, files in sounds.items():
        want = (picks or {}).get(role)
        hit = next((f for f in files if f["name"] == want), None) if want else None
        default[role] = (hit or files[0])["key"]
    return {"id": bank_id, "name": name, "from": origin, "sounds": sounds, "default": default}


def _scan_pack(root):
    found, seen = {}, 0
    for dirpath, dirnames, names in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d.lower() != "torrents"]
        for n in names:
            if not n.lower().endswith(SOUND_EXT) or n.startswith("."):
                continue
            seen += 1
            p = Path(dirpath, n)
            role = role_of(p)
            if role and _one_shot(p):
                found.setdefault(role, []).append(p)
        if seen > PER_PACK:
            break
    return found


def banks():
    """Every drum bank: [{id, name, from, sounds: {role: [{key, name}]}, default: {role: key}}],
    LMMS's kits first. Rebuilt when the sample folders change."""
    roots = [Path(f["path"]) for f in lmms.folders()]
    factory = lmms.factory_dir()
    key = [(str(r), r.stat().st_mtime_ns) for r in roots if r.exists()]
    if _cache["key"] == key:
        return _cache["banks"]
    _cache["paths"] = {}
    out = []
    drums = factory / "drums" if factory else None
    if drums and drums.is_dir():
        found = {}
        for p in drums.iterdir():
            role = role_of(p) if p.suffix.lower() in SOUND_EXT else None
            if role:
                found.setdefault(role, []).append(p)
        # the zaps and woods have no drum name: offered under percussion
        for p in drums.glob("zap*.ogg"):
            found.setdefault("perc", []).append(p)
        for name, picks in LMMS_KITS.items():
            pool = {r: list(v) for r, v in found.items()}
            for role, stem in picks.items():   # every hand pick is offered in its slot
                p = drums / f"{stem}.ogg"
                if p.exists() and p not in pool.setdefault(role, []):
                    pool[role].append(p)
            out.append(_bank(f"lmms-{name.lower()}", f"LMMS {name}", "LMMS factory drums", pool, picks))
    resolved = {r.resolve() for r in roots}
    for root in roots:
        if factory and root.resolve() == factory.resolve():
            continue
        for pack in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".") and p.name.lower() != "torrents"):
            if pack.resolve() in resolved:   # another sample folder (LMMS's working folder holds samples/): its packs come from there
                continue
            found = _scan_pack(pack)
            if all(found.get(r) for r in NEEDED):
                out.append(_bank(f"pack-{_key(pack)}", pack.name, f"Your samples ({root.name})", found))
    _cache.update(key=key, banks=out)
    return out


def load(keys):
    """The sounds named by key as uploads: {key: "upload:<id>"} (unknown keys left out)."""
    if not _cache["paths"]:
        banks()
    out = {}
    for k in keys:
        p = _cache["paths"].get(k)
        if p and p.exists():
            out[k] = "upload:" + uploads.save(p.read_bytes())["id"]
    return out
