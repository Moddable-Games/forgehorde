"""A comic script and its pages stay in step, both ways. Run: .venv/bin/python tests/test_comic_script.py"""
import os
import pathlib
import sys
import tempfile

os.environ["FORGE_DATA_DIR"] = tempfile.mkdtemp(prefix="forge-script-")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "server"))
from forge import comic_script as C, designs, scripts   # noqa: E402

TEXT = """# Night Shift #1: The Lift

**Style for the issue:** black and white manga, 0.7.

**Cast**

- **Mo**: the lift engineer.

---

## Cover

A lift shaft from below.

---

## Page 1: stuck

**Panel 1** (wide, establishing). A tower block at night.
- CAPTION: The lift stopped at nine.
- CAPTION: It always does.

**Panel 2.** Mo looks up from the toolbox.
- MO: I'm Mo. Who called the DJ?
- MO: Never mind.
- SFX: CLUNK

**Panel 3** (manga, close-up). A hand on a cable.
"""
issue = C.parse(TEXT)
assert issue["title"] == "Night Shift #1: The Lift" and issue["style"]["look"] == "manga" and issue["style"]["strength"] == 0.7
assert [p["id"] for p in issue["pages"][0]["panels"]] == ["1.1", "1.2", "1.3"] and issue["cover"]["description"] == "A lift shaft from below."
for p in C.panels_of(issue).values():
    for l in p["lines"]:
        assert TEXT[slice(*l["span"])] == l["text"]

script = scripts.save({"name": "Night Shift", "kind": "comic issue", "text": TEXT}, "test")
did = C.build(script, "test")["id"]


def lettering(ref):
    return [l for p in designs.get(did)["pages"] for l in p["layers"] if (l.get("comic") or {}).get("ref") == ref and l["type"] != "panel"]


def words(ref):
    return [w for l in lettering(ref) for w in C._pieces(l)]


def rewrite(a, b):
    s = scripts.get(script["id"])
    assert a in s["text"], a
    scripts.save({**s, "text": s["text"].replace(a, b)}, "test")


def by_hand(ref, old, new):
    d = designs.get(did)
    for p in d["pages"]:
        for l in p["layers"]:
            if (l.get("comic") or {}).get("ref") == ref and l["type"] != "panel":
                if l.get("text") == old:
                    l["text"] = new
                for q in l.get("parts") or []:
                    if q["text"] == old:
                        q["text"] = new
    designs.save(d, "test")


assert words("1.2") == ["I'M MO. WHO CALLED THE DJ?", "NEVER MIND.", "CLUNK"]
assert C.sync(did, "test")["notes"] == [] and designs.get(did)["rev"] == 1   # nothing to do changes nothing
# script -> page: the balloon grows for longer words, everything else stays where it was
other = [(l["x"], l["y"]) for l in lettering("1.1")]
small = lettering("1.2")[0]["w"] * lettering("1.2")[0]["h"]
rewrite("Who called the DJ?", "Who called the DJ up here at this hour of the night?")
assert "page now says" in C.sync(did, "test")["notes"][0]
assert words("1.2")[0].endswith("HOUR OF THE NIGHT?") and lettering("1.2")[0]["w"] * lettering("1.2")[0]["h"] > small
assert other == [(l["x"], l["y"]) for l in lettering("1.1")]
# page -> script: capitals come back as the script writes them
by_hand("1.2", "NEVER MIND.", "NEVER MIND THE DJ. I'M FINE.")
assert any("script now says" in n for n in C.sync(did, "test")["notes"])
assert "- MO: Never mind the DJ. I'm fine.\n" in scripts.get(script["id"])["text"], scripts.get(script["id"])["text"]
assert C._recase("THE KNIGHT MET NEON AND I LEFT. WHO ELSE?", "x y", C._vocabulary("- A: So the Knight met Neon and the cat.\n- B: Did the dog?")) \
    == "The Knight met Neon and I left. Who else?"
# a line in, a line out, in one go; the first piece of a linked balloon can go too
rewrite("- CAPTION: The lift stopped at nine.\n", "")
rewrite("- SFX: CLUNK", "- SFX: CLUNK\n- MO: That was new.")
C.sync(did, "test")
assert words("1.1") == ["IT ALWAYS DOES."] and words("1.2")[-1] == "THAT WAS NEW."
# changed in both places: neither is overwritten
rewrite("It always does.", "It always will.")
by_hand("1.1", "IT ALWAYS DOES.", "IT NEVER DOES.")
notes = C.sync(did, "test")["notes"]
assert "changed in both places" in notes[0] and words("1.1") == ["IT NEVER DOES."] and "It always will." in scripts.get(script["id"])["text"]
by_hand("1.1", "IT NEVER DOES.", "IT ALWAYS WILL.")   # settled by hand
assert C.sync(did, "test")["notes"] == []
# a new panel changes the numbering, so that page waits for its layout
rewrite("**Panel 3**", "**Panel 3.** A new one.\n- MO: Hello?\n\n**Panel 4**")
notes = C.sync(did, "test")["notes"]
assert len(notes) == 1 and "change its layout first" in notes[0]
# an older design without links finds its lines by panel and words
d = designs.get(did)
for p in d["pages"]:
    for l in p["layers"]:
        if l["type"] != "panel":
            l.pop("comic", None)
d["comic"].pop("script_id")
designs.save(d, "test")
assert len(lettering("1.2")) == 0 and "linked: 4" in C.sync(did, "test", script["id"])["notes"][0]   # one balloon holds two lines
assert len(lettering("1.2")) == 3
print("comic script ok")
