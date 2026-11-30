"""The cast: characters as their own objects (a book, book.py), shared by Define's People page, tools and agents.

A character holds what every tool needs to draw, redraw or voice them the same way each
time: how they look in words, rules (a face never shown), tags and an Avoid list for the
Redraw tool, the words that name them in a script, their characteristics (traits), their
voice, and their media: pictures, sounds and videos, made here or anywhere else.

Media are kept or rejected on the People page (built-in approvals): only kept items are used
(as references, voice samples, training sets). A pose picture names its pose ("back",
"sit-stool"), so a comic panel can ask for the character in that pose (best()).

Traits are plain words per characteristic (TRAITS: gender, age, height, hair...), for prompts,
LoRA captions and voices alike; "not decided" or "never shown" keeps one out of every prompt
and caption (prompt_words()).

One JSON file per character in data/cast/<id>.json:
    {"id", "name", "role", "description",
     "rules": {"hide_face": bool, "neutral": bool},   neutral: never gendered words or tags
     "notes", "tags", "avoid", "match": [words that name them in a script],
     "traits": {trait: words},                         keys from TRAITS
     "portrait": src or "",
     "voice": {"voice", "treatment", "language", "sample": src or ""},
     "media": [item, ...],
     "updated", "by", "rev"}
An item:
    {"id", "src", "type": "image" | "audio" | "video", "kind" (KINDS[type]),
     "label" (a pose's id, or a short name), "tags": [...],
     "status": "waiting" | "kept" | "rejected", "note", "added", "by"}
src is what tools take as an input: an upload id ("<32 hex>.png", .mp3, .mp4...) or
"job:<job id>/<file>". Characters saved before media had "pictures" (images only): read
as media.
"""
from . import book
from .book import AUDIO, Conflict, ID, STATUSES, slug, text   # noqa: F401 (used by routes and tools)

KINDS = {"image": ("reference", "pose", "game", "faceset", "scene"),
         "audio": ("voice", "line", "theme", "effect"),     # a voice sample, a spoken line, music, a sound they make
         "video": ("motion", "clip")}                        # how they move, a scene with them
# Characteristics, in the order the People page shows them: (key, label, hint).
TRAITS = [
    ("species", "Kind", "human, cyborg, android, robot, spirit..."),
    ("gender", "Gender", ""), ("pronouns", "Pronouns", "they/them, she/her..."),
    ("heritage", "Heritage or ethnicity", ""), ("age", "Age", "a number or a range: 30s, elderly"),
    ("height", "Height", "tall, 1.9 m..."), ("build", "Build", "slight, broad, heavy..."),
    ("skin", "Skin", ""), ("hair", "Hair", "colour, length, style"), ("eyes", "Eyes", ""),
    ("face", "Face", "shape, features, expression"), ("marks", "Marks", "scars, tattoos, implants, make-up"),
    ("outfit", "Outfit", "what they always wear"), ("colours", "Colours", "their palette"),
    ("accessories", "Carries", "props, weapons, tools"),
    ("personality", "Personality", ""), ("speech", "Way of speaking", "accent, pace, catchphrases"),
    ("languages", "Languages", ""), ("origin", "From", "district, country, backstory in a line"),
    ("occupation", "Occupation", ""),
]


def _upgrade(d):
    """A character saved before media (images in "pictures") as one with media."""
    if d is not None and "media" not in d:
        d["media"] = [{"type": "image", **m} for m in d.pop("pictures", None) or []]
        d.setdefault("traits", {})
    return d


def _extra(doc, who):
    rules = doc.get("rules") or {}
    voice = doc.get("voice") or {}
    sample = str(voice.get("sample") or "")
    if sample and not AUDIO.match(sample):
        raise ValueError("a voice sample is an uploaded sound or job:<job id>/<file>")
    return {"rules": {"hide_face": bool(rules.get("hide_face")), "neutral": bool(rules.get("neutral"))},
            "voice": {"voice": text(voice.get("voice"), 60, "the voice"), "treatment": text(voice.get("treatment"), 60, "the treatment"),
                      "language": text(voice.get("language"), 20, "the language"), "sample": sample}}


def _rule_words(d):
    # a hidden face spelled out, because a model that is not told fills the hood with a face
    return ["The face is always hidden: inside the hood only shadow, no face, no skin"] if (d.get("rules") or {}).get("hide_face") else []


BOOK = book.Book("cast", "character", KINDS, TRAITS, face_kinds=("reference", "game", "pose", "scene"),
                 unprompted=("personality", "speech", "languages", "pronouns", "origin"),
                 extra=_extra, upgrade=_upgrade, rule_words=_rule_words)
TRAIT_KEYS = BOOK.trait_keys
STORE = BOOK.store
listing, face, get, save, add_media, mark, delete, prompt_words, meta = (
    BOOK.listing, BOOK.face, BOOK.get, BOOK.save, BOOK.add_media, BOOK.mark, BOOK.delete, BOOK.prompt_words, BOOK.meta)


def best(cid, pose=None, kinds=("pose", "reference", "game")):
    """The kept picture to use as this character's reference: the kept pose with that label
    if asked and there is one, else the first kept picture by kind (pose, reference, game; when
    the asked pose is missing, a reference comes before any other pose). None if nothing is kept."""
    return BOOK.best(cid, pose, kinds)
