"""Recipes move a batch on step by step: approval, picking, another try, failures, hidden
faces and stopping. Tool runs are stand-ins (no model loads). Run: .venv/bin/python tests/test_recipes.py"""
import os
import pathlib
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="forge-recipes-")
os.environ["FORGE_DATA_DIR"] = TMP
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "server"))
from forge import cast, events, jobs, recipes, uploads   # noqa: E402

events.record = lambda *a, **k: None
for folder in (jobs.JOBS, jobs.OUTPUTS, uploads.UPLOADS):
    folder.mkdir(parents=True, exist_ok=True)
jobs._runners["tool"] = None   # queued runs stay queued: this test ends them itself
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
MP3 = b"ID3" + b"0" * 20


def upload(n, data, ext):
    name = f"{n:032x}.{ext}"
    (uploads.UPLOADS / name).write_bytes(data)
    return name


def end(run, i, n, files=(), error=None):
    """The queue's part: the cell's job ends with these files, or fails."""
    job = jobs.get(recipes.run_get(run["id"])["cells"][i][n]["job"])
    for f in files:
        path = jobs.OUTPUTS / job["id"] / f
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(PNG)
    job.update(status="failed" if error else "done", error=error, result={"files": list(files)})
    jobs._write(job)
    jobs._ended(job)
    return job


def states(run):
    return [[c["state"] for c in row] for row in recipes.run_get(run["id"])["cells"]]


def refused(fn, *args):
    try:
        fn(*args)
    except ValueError as e:
        return str(e)
    raise AssertionError(f"{fn.__name__}{args} should be refused")


# a batch goes on item by item; approval holds, and the picked file goes to the next step
pics = [upload(1, PNG, "png"), upload(2, PNG, "png")]
run = recipes.start("cut-out-print", [{"file": p} for p in pics], "test")
assert states(run) == [["running", "waiting"]] * 2
end(run, 0, 0, ["cutout.png", "mask.png"])
assert states(run) == [["approve", "waiting"], ["running", "waiting"]] and recipes.waiting()[0]["count"] == 1
assert "one of its files" in refused(recipes.decide, run["id"], 0, 0, "approve", "owner", "nope.png")
recipes.decide(run["id"], 0, 0, "approve", "owner")
cell = recipes.run_get(run["id"])["cells"][0]
assert jobs.get(cell[1]["job"])["params"]["inputs"]["image"] == f"job:{cell[0]['job']}/cutout.png"
assert "nothing to decide" in refused(recipes.decide, run["id"], 0, 0, "reject", "owner")
# a failure stops only its own item; trying again carries on; leaving out ends the item
end(run, 1, 0, error="out of memory")
end(run, 0, 1, ["upscaled.png", "compare.png"])
assert states(run) == [["done", "done"], ["failed", "waiting"]] and recipes.run_get(run["id"])["status"] == "done"
recipes.decide(run["id"], 1, 0, "again", "test")
assert states(run)[1] == ["running", "waiting"]
end(run, 1, 0, ["cutout.png"])
recipes.decide(run["id"], 1, 0, "reject", "owner")
assert states(run)[1] == ["rejected", "waiting"] and recipes.run_get(run["id"])["status"] == "done"

# texts fill the prompt; another try takes new seeds, past the ones already drawn
run = recipes.start("props-from-a-list", [{"text": "a red kettle"}], "test")
first = end(run, 0, 0, ["z-7.png", "z-8.png"])
assert first["params"]["inputs"]["prompt"].startswith("a red kettle, one single object")
recipes.decide(run["id"], 0, 0, "again", "owner")
again = end(run, 0, 0, ["z-9.png", "z-10.png"])
assert again["params"]["inputs"]["seed"] == first["params"]["inputs"]["seed"] + 2
recipes.decide(run["id"], 0, 0, "approve", "owner", "z-10.png")
assert jobs.get(recipes.run_get(run["id"])["cells"][0][1]["job"])["params"]["inputs"]["image"].endswith("/z-10.png")
# stopping cancels what is queued
recipes.stop(run["id"], "test")
assert states(run) == [["done", "stopped"]]
assert jobs.get(recipes.run_get(run["id"])["cells"][0][1]["job"])["status"] == "cancelled"

# people: the approved faceset is kept on their page; a hidden face is drawn hidden, with no talking head
media = lambda n: [{"src": upload(n, PNG, "png"), "kind": "reference", "status": "kept"},
                   {"src": upload(n + 1, MP3, "mp3"), "kind": "voice", "status": "kept"}]
cast.BOOK.save({"name": "Ada", "description": "a tailor", "media": media(10)}, "test")
cast.BOOK.save({"name": "Visor", "description": "a guard", "rules": {"hide_face": True, "neutral": True}, "media": media(20)}, "test")
cast.BOOK.save({"name": "Mute", "description": "a mime", "media": media(30)[:1]}, "test")
run = recipes.start("faceset-talking-head", [{"person": p} for p in ("ada", "visor", "mute")], "test")
assert states(run) == [["running", "waiting"]] * 3, recipes.run_get(run["id"])["cells"]
assert jobs.get(recipes.run_get(run["id"])["cells"][1][0]["job"])["params"]["inputs"]["face"] == "hidden"
for i in range(3):
    end(run, i, 0, ["faceset.png", "01-neutral.png"])
    recipes.decide(run["id"], i, 0, "approve", "owner")
assert states(run) == [["done", "running"], ["done", "skipped"], ["done", "failed"]]
assert "no kept voice" in recipes.run_get(run["id"])["cells"][2][1]["error"]
ada = cast.get("ada")["media"]
assert ada[-1]["src"].endswith("/01-neutral.png") and ada[-1]["status"] == "kept"
talk = jobs.get(recipes.run_get(run["id"])["cells"][0][1]["job"])["params"]
assert talk["person"] == "ada" and talk["inputs"]["portrait"] == ada[-1]["src"] and talk["inputs"]["speech"].endswith(".mp3")

# what cannot work is refused before anything is queued
assert "needs image" in refused(recipes.save, {"name": "x", "steps": [{"tool": "vectorise"}]}, "test")
assert "earlier step" in refused(recipes.save, {"name": "x", "steps": [{"tool": "vectorise", "takes": {"image": "step.1"}}]}, "test")
assert "no input" in refused(recipes.save, {"name": "x", "steps": [{"tool": "vectorise", "inputs": {"wrong": 1}, "takes": {"image": "item"}}]}, "test")
assert "listed choices" in refused(recipes.save, {"name": "x", "steps": [{"tool": "vectorise", "inputs": {"engine": "paint"}, "takes": {"image": "item"}}]}, "test")
assert "needs an image file" in refused(recipes.start, "cut-out-vectorise", [{}], "test")
assert "People page" in refused(recipes.start, "faceset-talking-head", [{"person": "nobody"}], "test")
refused(recipes.get, "../../etc/passwd")
print("recipes ok")
