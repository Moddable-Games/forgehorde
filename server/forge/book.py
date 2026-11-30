"""A book: things the stories use, as their own objects, shared by the Define pages, tools and
agents. The cast (people, cast.py) and the places (locations.py) are both books; they differ
only in what an entry holds beyond the common fields, their media kinds and their traits.

An entry holds what every tool needs to draw, redraw or voice it the same way each time: how
it looks in words, tags and an Avoid list for the Redraw tool, the words that name it in a
script, its characteristics (traits) and its media: pictures, sounds and videos, made here or
anywhere else. Media are kept or rejected on its Define page (built-in approvals): only kept
items are used (as references, samples, training sets).

One JSON file per entry in data/<book>/<id>.json:
    {"id", "name", "role", "description", "notes", "tags", "avoid",
     "match": [words that name it in a script], "traits": {trait: words},
     "portrait": src or "", "media": [item, ...], ...the book's own fields,
     "updated", "by", "rev"}
An item:
    {"id", "src", "type": "image" | "audio" | "video", "kind" (kinds[type]),
     "label" (a pose's id, or a short name), "tags": [...],
     "status": "waiting" | "kept" | "rejected", "note", "added", "by"}
src is what tools take as an input: an upload id ("<32 hex>.png", .mp3, .mp4...) or
"job:<job id>/<file>".
"""
import json
import re
import time
import uuid

from .config import DATA

ID = re.compile(r"^[a-z0-9-]{2,40}$")
SRC = re.compile(r"^([0-9a-f]{32}\.(png|jpg|webp|gif|wav|mp3|flac|ogg|mp4|webm)"
                 r"|job:[0-9]{8}-[0-9]{6}-[0-9a-f]{6}/(?!.*\.\.)[A-Za-z0-9._/-]+)$")
IMAGE_SRC = re.compile(r"\.(png|jpg|jpeg|webp|gif)$", re.I)
AUDIO = re.compile(r"^([0-9a-f]{32}\.(wav|mp3|flac|ogg)"
                   r"|job:[0-9]{8}-[0-9]{6}-[0-9a-f]{6}/(?!.*\.\.)[A-Za-z0-9._/-]+)$")
EXT_TYPE = {**{e: "image" for e in ("png", "jpg", "jpeg", "webp", "gif")}, **{e: "audio" for e in ("wav", "mp3", "flac", "ogg")},
            **{e: "video" for e in ("mp4", "webm")}}
STATUSES = ("waiting", "kept", "rejected")
MAX_MEDIA = 800
UNSAID = re.compile(r"not decided|never shown|undecided|hidden|unknown", re.I)


class Conflict(Exception):
    def __init__(self, stored):
        super().__init__("changed since you opened it")
        self.stored = stored


def text(v, most, what):
    v = "" if v is None else str(v)
    if len(v) > most:
        raise ValueError(f"{what} is too long ({most} characters at most)")
    return v.strip()


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:40] or uuid.uuid4().hex[:8]


class Book:
    """noun: "character" or "place" (for messages); kinds: {type: (kind, ...)}, the first kind of
    each type its default; traits: [(key, label, hint)]; face_kinds: the kinds that may stand for
    an entry, in order; unprompted: traits never put in a picture prompt; extra(doc, who) cleans
    the book's own fields; upgrade(d) brings an older saved entry up to date; rule_words(d) adds
    sentences to the prompt."""

    def __init__(self, folder, noun, kinds, traits, face_kinds, unprompted=(), extra=None, upgrade=None, rule_words=None):
        self.store = DATA / folder
        self.store.mkdir(parents=True, exist_ok=True)
        self.noun, self.kinds, self.traits = noun, kinds, traits
        self.trait_keys = [k for k, _, _ in traits]
        self.face_kinds, self.unprompted = face_kinds, set(unprompted)
        self._extra, self._upgrade, self._rule_words = extra, upgrade, rule_words

    def _path(self, eid):
        if not ID.match(eid or ""):
            raise ValueError(f"a {self.noun} id is 2-40 lowercase letters, digits and dashes")
        return self.store / f"{eid}.json"

    def _load(self, p):
        d = json.loads(p.read_text())
        return self._upgrade(d) if self._upgrade else d

    def _count(self, d):
        items = d.get("media") or []
        return {s: sum(1 for m in items if m.get("status") == s) for s in STATUSES}

    def listing(self, fields=("id", "name", "role", "rules", "updated", "by", "rev")):
        """Every entry, by name, without the media list (counts by status instead)."""
        out = []
        for p in self.store.glob("*.json"):
            d = self._load(p)
            out.append({k: d.get(k) for k in fields} | {"portrait": self.face(d), "media": self._count(d)})
        return sorted(out, key=lambda d: re.sub(r"^(the|a|an) ", "", d["name"].lower()))   # The Knight under K

    def face(self, d):
        """The picture that stands for the entry: its chosen portrait, else the first kept
        picture of the book's face kinds, in order."""
        if d.get("portrait"):
            return d["portrait"]
        kept = [m for m in d.get("media") or [] if m.get("status") == "kept" and m.get("type", "image") == "image"]
        for kind in self.face_kinds:
            hit = next((p for p in kept if p["kind"] == kind), None)
            if hit:
                return hit["src"]
        return ""

    def get(self, eid):
        p = self._path(eid)
        return self._load(p) if p.exists() else None

    def item(self, m, who):
        src = str(m.get("src", ""))
        if not SRC.match(src):
            raise ValueError(f"an item's src is an upload id or job:<job id>/<file>, not {src[:60]}")
        ext = src.rsplit(".", 1)[-1].lower()
        kind_of = m.get("type") or EXT_TYPE.get(ext, "image")
        if kind_of not in self.kinds:
            raise ValueError(f"an item's type is one of {', '.join(self.kinds)}")
        if EXT_TYPE.get(ext) and EXT_TYPE[ext] != kind_of:
            raise ValueError(f"{src[:60]} is {EXT_TYPE[ext]}, not {kind_of}")
        kind = m.get("kind") or self.kinds[kind_of][0]
        if kind not in self.kinds[kind_of]:
            raise ValueError(f"the kind of {kind_of} is one of {', '.join(self.kinds[kind_of])}")
        status = m.get("status", "waiting")
        if status not in STATUSES:
            raise ValueError(f"an item's status is one of {', '.join(STATUSES)}")
        tags = [text(t, 40, "a tag") for t in (m.get("tags") or [])][:20]
        return {"id": m.get("id") or uuid.uuid4().hex[:10], "src": src, "type": kind_of, "kind": kind,
                "label": text(m.get("label"), 60, "an item's label"), "tags": [t for t in tags if t],
                "status": status, "note": text(m.get("note"), 400, "an item's note"),
                "added": m.get("added") or round(time.time(), 3), "by": m.get("by") or who}

    def _clean(self, doc, who):
        name = text(doc.get("name"), 80, "the name")
        if not name:
            raise ValueError(f"a {self.noun} needs a name")
        media = [self.item(m, who) for m in doc.get("media") or []]
        if len(media) > MAX_MEDIA:
            raise ValueError(f"{MAX_MEDIA} media items at most per {self.noun}")
        traits = doc.get("traits") or {}
        unknown = set(traits) - set(self.trait_keys)
        if unknown:
            raise ValueError(f"unknown traits: {', '.join(sorted(unknown))} (traits are {', '.join(self.trait_keys)})")
        portrait = str(doc.get("portrait") or "")
        if portrait and not (SRC.match(portrait) and IMAGE_SRC.search(portrait)):
            raise ValueError("the portrait is an upload id or job:<job id>/<file>")
        out = {
            "name": name, "role": text(doc.get("role"), 120, "the role"),
            "description": text(doc.get("description"), 2000, "the description"),
            "notes": text(doc.get("notes"), 4000, "the notes"),
            "tags": text(doc.get("tags"), 600, "the tags"), "avoid": text(doc.get("avoid"), 600, "the Avoid list"),
            "match": [m for m in (text(m, 60, "a script word").lower() for m in (doc.get("match") or [])[:20]) if m],
            "portrait": portrait,
            "traits": {k: v for k in self.trait_keys if (v := text(traits.get(k), 200, f"the {k} trait"))},
            "media": media,
        }
        return out | (self._extra(doc, who) if self._extra else {})

    def save(self, doc, who, base_rev=None):
        """Create (no id: one is made from the name) or replace an entry. A base_rev older than
        the stored one raises Conflict with the stored entry."""
        if self._upgrade:
            doc = self._upgrade(dict(doc))
        out = self._clean(doc, who)
        eid = doc.get("id") or slug(out["name"])
        stored = self.get(eid)
        if stored and not doc.get("id"):
            raise ValueError(f"there is already a {self.noun} {eid}")
        if stored and base_rev is not None and int(base_rev) != stored.get("rev", 0):
            raise Conflict(stored)
        out |= {"id": eid, "updated": round(time.time(), 3), "by": who, "rev": (stored or {}).get("rev", 0) + 1}
        tmp = self._path(eid).with_suffix(".tmp")
        tmp.write_text(json.dumps(out, indent=1))
        tmp.replace(self._path(eid))
        return out

    def _change(self, eid, who, fn):
        """Read, change and save an entry (the small edits agents and buttons make)."""
        d = self.get(eid)
        if not d:
            raise ValueError(f"no such {self.noun}")
        fn(d)
        return self.save(d, who, d["rev"])

    def add_media(self, eid, items, who):
        """Add media (each {src, type, kind, label, tags, status, note}); a src already there is skipped."""
        def fn(d):
            have = {m["src"] for m in d["media"]}
            for m in items:
                if m.get("src") not in have:
                    d["media"].append(self.item(m, who))
                    have.add(m.get("src"))
        return self._change(eid, who, fn)

    def mark(self, eid, item_id, who, status=None, note=None, label=None, kind=None):
        """Keep or reject an item, or change its note, label or kind."""
        def fn(d):
            m = next((m for m in d["media"] if m["id"] == item_id), None)
            if not m:
                raise ValueError("no such item")
            kinds = self.kinds[m.get("type", "image")]
            if kind is not None and kind not in kinds:
                raise ValueError(f"the kind of {m.get('type', 'image')} is one of {', '.join(kinds)}")
            for key, value in (("status", status), ("note", note), ("label", label), ("kind", kind)):
                if value is not None:
                    m[key] = value
        return self._change(eid, who, fn)

    def delete(self, eid):
        p = self._path(eid)
        if p.exists():
            p.unlink()
            return True
        return False

    def best(self, eid, label=None, kinds=None):
        """The kept picture to use as this entry's reference: the kept picture of the first kind
        with that label if asked and there is one (a pose, a view), else the first kept picture
        by kind (a general reference coming before another labelled one). None if nothing is kept."""
        d = self.get(eid)
        if not d:
            raise ValueError(f"no such {self.noun}")
        kinds = list(kinds or self.face_kinds)
        kept = [m for m in d["media"] if m["status"] == "kept" and m.get("type", "image") == "image"]
        if label:
            hit = next((p for p in kept if p["kind"] == kinds[0] and p["label"] == label), None)
            if hit:
                return hit
            kinds = kinds[1:] + kinds[:1]
        for kind in kinds:
            hit = next((p for p in kept if p["kind"] == kind), None)
            if hit:
                return hit
        return None

    def prompt_words(self, d):
        """The entry in words for a picture prompt: the description, then every trait that is
        decided and may be shown, then the book's rule sentences."""
        parts = [d.get("description") or d.get("name", "")]
        labels = {k: label for k, label, _ in self.traits}
        seen = [f"{labels[k].lower()}: {v}" for k, v in (d.get("traits") or {}).items()
                if v and k in labels and not UNSAID.search(v) and k not in self.unprompted]
        if seen:
            parts.append("; ".join(seen))
        parts += self._rule_words(d) if self._rule_words else []
        return ". ".join(p.strip().rstrip(".") for p in parts if p) + "."

    def meta(self):
        return {"traits": [{"key": k, "label": label, "hint": hint} for k, label, hint in self.traits], "kinds": self.kinds,
                "noun": self.noun}
