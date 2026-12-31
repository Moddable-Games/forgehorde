"""Rig walk tool: a Neon Knights NPC's walk sheet from a bone rig built on its own idle picture
(OpenBone, MIT), for Studio's walk layout (4096 x 1536: up, left, down, right; 8 frames).

The work is done by the Neon Knights scripts in rpgjs/tools/art/openbone (prep.py cuts the
idle into layers with the SAM part masks in art/npcs/PARTS/<ID>; side-walk.ts and
front-walk.ts build the rigs through OpenBone's own edit operations; walk-sheet.py renders
and assembles). This runner passes the settings, then lays out what came out for checking:
the parts each view was cut into, the rigs (self-contained .obone files that open in
OpenBone's editor), and the sheet beside the character's current layered walk.

  run.py --list    rewrite characters.json from the characters that have leg cut-outs

stdin:  {"inputs": {"character", "stride", "step", "swing", "bob", "front_step", "sway", "pixels", "colours"}, "outdir": "..."}
stdout: last line {"files": [...], "text": "...", "data": {...}}
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

RPGJS = Path("/Applications/MAMP/htdocs/rpgjs")
SCRIPTS = RPGJS / "tools/art/openbone"
PARTS = RPGJS / "art/npcs/PARTS"
LAYERED = RPGJS / "art/npcs/WALK/layered"
OB = Path(__file__).resolve().parents[2] / ".cache/envs/src/openbone"
PY = str(RPGJS / "tools/audio/.venv/bin/python")
NEED = {"left": ["legs"], "right": ["legs"], "down": ["leg_l", "leg_r"], "up": ["leg_l", "leg_r"]}
ROWS = ["up", "left", "down", "right"]


def log(line):
    print(line, file=sys.stderr, flush=True)


def characters():
    out = []
    for d in sorted(PARTS.iterdir()):
        if (d / "points.json").exists() and all((d / f"{v}_{n}.png").exists() for v, ns in NEED.items() for n in ns):
            arms = all((d / f"{v}_arm_near.png").exists() for v in ("left", "right"))
            far = any((d / f"{v}_leg_far.png").exists() for v in ("left", "right"))
            name = d.name.replace("NPC_", "").replace("_", " ").title()
            notes = ", ".join(x for x in ("arms swing" if arms else "arms still", "own far leg" if far else "") if x)
            out.append({"value": d.name, "label": f"{name} ({notes})"})
    return out


def run(cmd, cwd=None):
    env = dict(os.environ, PATH="/opt/homebrew/bin:/usr/local/bin:" + os.environ.get("PATH", ""))
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)
    if r.returncode:
        raise SystemExit(r.stderr.strip()[-1200:] or r.stdout.strip()[-1200:])
    return r.stdout


def parts_sheet(work, out):
    """Every view's layers side by side on a dark ground, as the rig saw them."""
    from PIL import Image, ImageDraw
    tiles = []
    for view in ROWS:
        d = work / view
        rig = json.loads((d / "rig.json").read_text())
        names = [n for n in rig["boxes"]]
        tiles.append((view, rig.get("mirror"), [(n, Image.open(d / f"{n}.png").convert("RGBA")) for n in names]))
    width = max(sum(im.width + 16 for _, im in t[2]) + 16 for t in tiles)
    heights = [max(im.height for _, im in t[2]) + 40 for t in tiles]
    sheet = Image.new("RGBA", (max(width, 400), sum(heights)), (34, 36, 52, 255))
    g = ImageDraw.Draw(sheet)
    y = 0
    for (view, mirror, ims), h in zip(tiles, heights):
        g.text((16, y + 8), f"{view}" + (" (rigged flipped: it faces left)" if mirror else ""), fill=(230, 230, 240))
        x = 16
        for name, im in ims:
            sheet.alpha_composite(im, (x, y + 30))
            g.text((x, y + 30 + im.height - 2), name, fill=(170, 175, 200))
            x += im.width + 16
        y += h
    sheet.save(out)


def compare_gif(sheet_path, npc, out):
    """The new walk beside the current layered one, each direction, frame by frame."""
    from PIL import Image, ImageDraw
    old_path = LAYERED / f"{npc}.png"
    if not old_path.exists():
        return False
    new, old = Image.open(sheet_path).convert("RGBA"), Image.open(old_path).convert("RGBA")
    if old.size != new.size:
        return False
    frames = []
    for i in range(8):
        f = Image.new("RGBA", (4 * 200, 2 * 384 + 40), (34, 36, 52, 255))
        g = ImageDraw.Draw(f)
        g.text((8, 4), "Rigged walk (new)", fill=(230, 230, 240))
        g.text((8, 384 + 24), "Layered walk (current)", fill=(230, 230, 240))
        for k, view in enumerate(["down", "left", "right", "up"]):
            r = ROWS.index(view)
            for row, src in enumerate((new, old)):
                f.alpha_composite(src.crop((i * 512 + 156, r * 384, i * 512 + 356, r * 384 + 384)), (k * 200, 20 + row * (384 + 20)))
        frames.append(f.convert("RGB"))
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=125, loop=0)
    return True


def pixel_walk(sheet_path, size, colours, outdir):
    """The finished sheet as pixel art. One grid lies over the whole sheet (its cells divide by
    2, 4 and 8), so the figure moves in whole pixels, and one palette serves every frame."""
    import numpy as np
    from PIL import Image
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sprite-sheet"))
    import sprite
    sheet = np.array(Image.open(sheet_path).convert("RGBA"))
    palette = sprite.make_palette([sheet], colours)
    small = Image.fromarray(sprite.pixelate(sheet, size, palette))
    small.save(outdir / "walk-pixel.png")
    small.resize((small.width * size, small.height * size), Image.NEAREST).save(outdir / "walk-sheet-pixel.png")
    w, h = 512 // size, 384 // size
    zoom = max(1, 384 // h)
    frames = []
    for i in range(8):
        f = Image.new("RGBA", (4 * w, h), (34, 36, 52, 255))
        for k, view in enumerate(["down", "left", "right", "up"]):
            r = ROWS.index(view)
            f.alpha_composite(small.crop((i * w, r * h, (i + 1) * w, (r + 1) * h)), (k * w, 0))
        frames.append(f.resize((f.width * zoom // 2, f.height * zoom // 2), Image.NEAREST).convert("RGB"))
    frames[0].save(outdir / "walk-pixel.gif", save_all=True, append_images=frames[1:], duration=125, loop=0)
    return ["walk-pixel.gif", "walk-pixel.png", "walk-sheet-pixel.png"], len(palette)


def main():
    if "--list" in sys.argv:
        (Path(__file__).parent / "characters.json").write_text(json.dumps(characters(), indent=1))
        print(f"{len(characters())} characters")
        return
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    npc = i["character"]
    if not (PARTS / npc / "points.json").exists():
        raise SystemExit(f"No part cut-outs for {npc} in {PARTS}")
    if not (OB / "node_modules").exists():
        raise SystemExit(f"OpenBone is not installed in {OB} (pnpm install --frozen-lockfile there)")
    started = time.time()
    size = int(i.get("pixels") or 0)
    whole = lambda v: round(v / size) * size if size else v   # body moves that small would only flicker on the grid
    bob, sway = whole(i.get("bob", 3)), whole(i.get("sway", 2.5))
    side = f"--stride={i.get('stride', 0.19)} --step={i.get('step', 0.095)} --swing={i.get('swing', 14)} --bob={bob}"
    front = f"--step={i.get('front_step', 0.07)} --bob={bob} --sway={sway}"
    work = outdir / "work"
    log(f"rigging {npc}: four views, 8 frames each")
    run([PY, str(SCRIPTS / "walk-sheet.py"), npc, str(work), str(outdir / "walk-sheet.png"),
         "--gif", str(outdir / "walk.gif"), "--side", side, "--front", front])
    files = ["walk-sheet.png", "walk.gif"]
    if compare_gif(outdir / "walk-sheet.png", npc, outdir / "compare.gif"):
        files.append("compare.gif")
    colours = None
    if size:
        log(f"pixel art: {512 // size} x {384 // size} cells")
        made, colours = pixel_walk(outdir / "walk-sheet.png", size, int(i.get("colours", 32)), outdir)
        files += made
    parts_sheet(work, outdir / "parts.png")
    files.append("parts.png")
    log("packing the rigs")
    for view in ROWS:
        exp = work / view / "export"
        run(["pnpm", "-s", "cli", "export", str(work / view / "walk.obone"), "--format", "obone", "--embed", "--out", str(exp)], cwd=OB)
        made = next(exp.glob("*.obone"))
        shutil.move(made, outdir / f"rig-{view}.obone")
        files.append(f"rig-{view}.obone")
    mirrored = [v for v in ROWS if json.loads((work / v / "rig.json").read_text()).get("mirror")]
    shutil.rmtree(work)
    print(json.dumps({"files": files, "text": f"{npc}: walk sheet 4096 x 1536 (up, left, down, right; 8 frames each)", "data": {
        "character": npc, "took_seconds": round(time.time() - started, 1), "rigged_flipped": mirrored, "pixel_size": size or None, "colours": colours,
        "settings": {"side": side, "front": front}}}))


if __name__ == "__main__":
    main()
