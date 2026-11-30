"""Places: locations as their own objects (a book, book.py), shared by Define's Places page,
tools and agents, as the cast is for characters. A place is a building, a street, a room or a
landmark: how it looks in words, its characteristics (where it stands, its size, who works
there...) and its media: the game's own picture of it (front), where it stands on the map
(location), photographs and illustrations of it alone (photo) or in its street (scene), its
rooms (interior), its music and ambience. Media are kept or rejected on the Places page.

Saved in data/places/<id>.json (the shape in book.py; no fields of its own). Served at
/api/locations (/api/places is the Gallery's save folders).
"""
from . import book
from .book import Conflict, ID, STATUSES   # noqa: F401 (used by routes)

KINDS = {"image": ("front", "location", "photo", "scene", "interior", "map"),
         "audio": ("music", "ambience", "effect"),
         "video": ("flythrough", "clip")}
# Characteristics, in the order the Places page shows them: (key, label, hint).
TRAITS = [
    ("type", "Kind", "club, noodle bar, tower, landmark, street..."),
    ("district", "District", "District 42"), ("map", "Map", "the game map it is on"),
    ("position", "Where", "tile position, which street, what it faces"),
    ("piece", "Game piece", "its library element, e.g. CLUB_01"),
    ("size", "Size", "footprint in tiles, storeys"),
    ("style", "Style", "architecture, materials"),
    ("signage", "Signs", "words on its signs, in which script"),
    ("lighting", "Lighting", "neon colours, windows, glow"),
    ("colours", "Colours", "its palette"),
    ("neighbours", "Neighbours", "what stands beside and across from it"),
    ("rooms", "Rooms", "its interiors"),
    ("people", "People", "who works or lives there"),
    ("music", "Music", "its track"),
    ("mood", "Mood", "how it feels at night"),
    ("history", "History", "a line of backstory"),
]
BOOK = book.Book("places", "place", KINDS, TRAITS, face_kinds=("front", "photo", "scene", "location"),
                 unprompted=("map", "position", "piece", "rooms", "people", "music", "history"))
listing, face, get, save, add_media, mark, delete, prompt_words, meta, best = (
    BOOK.listing, BOOK.face, BOOK.get, BOOK.save, BOOK.add_media, BOOK.mark, BOOK.delete, BOOK.prompt_words, BOOK.meta, BOOK.best)
