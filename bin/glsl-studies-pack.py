#!/usr/bin/env python3
"""Builds plugins/isf/glsl-studies from a clone of github.com/gokayfem/glsl-studies (MIT):
every standalone study (a GLSL ES 3.00 fragment shader with its own main) becomes one .fs
file with an ISF-style header (name, collection, credit, "GLSL": "300 es") over the
untouched source. js/fx/isf.js draws "300 es" files with its own small WebGL2 runner (the ISF
renderer is WebGL1), setting uResolution, uTime and the controls the header lists.

  bin/glsl-studies-pack.py [clone dir]   (default .cache/vendor/glsl-studies)
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".cache" / "vendor" / "glsl-studies"
OUT = ROOT / "plugins" / "isf" / "glsl-studies"
BLANK = ["Ceramics 06 Hand blown glass seeds and striae", "Foams 05 Natural cork lenticels and cells", "Fur 05 Lion mane",
         "Metals 03 Metallic flake clearcoat car paint", "Metals 08 Electroplated chrome blistering",
         "Thermal 03 Lichtenberg electrical breakdown"]


def title(collection, stem):
    words = re.sub(r"^\d+[_-]?", "", stem).replace("_", " ").replace("-", " ").strip()
    num = re.match(r"^(\d+)", stem)
    name = f"{collection.capitalize()} {num.group(1) + ' ' if num else ''}{words.capitalize()}"
    return re.sub(r"[^A-Za-z0-9 _.+()-]", "", name)[:80].strip()


def main():
    commit = subprocess.run(["git", "-C", str(SRC), "log", "-1", "--format=%H"], capture_output=True, text=True).stdout.strip()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    made, seen = 0, set()
    for f in sorted(SRC.rglob("*.glsl")):
        rel = f.relative_to(SRC)
        if rel.parts[0] in (".git", "previews", "review") or "examples" in rel.parts and rel.parts[0] in ("common", "sculpt"):
            continue
        text = f.read_text(errors="replace")
        if "void main" not in text or not text.lstrip().startswith("#version 300 es") or "#include" in text:
            continue
        name = title(rel.parts[0], f.stem)
        if name in seen:
            name = title(rel.parts[0], "_".join(rel.parts[1:]).replace(".glsl", ""))
        seen.add(name)
        inputs = []
        if re.search(r"uniform\s+float\s+uOpen\b", text):
            inputs.append({"NAME": "uOpen", "LABEL": "Alternate state", "TYPE": "float", "MIN": -1.0, "MAX": 1.0, "DEFAULT": 0.0})
        sets = {}
        if re.search(r"uniform\s+int\s+uLightMask\b", text):
            sets["uLightMask"] = 7   # every light (fibres/README.md)
        header = {"CREDIT": "gokayfem, glsl-studies (MIT)", "DESCRIPTION": f"{name}: a procedural {rel.parts[0]} study drawn entirely in the shader.",
                  "ISFVSN": "2", "CATEGORIES": ["Generator", "Procedural", rel.parts[0].capitalize()], "GLSL": "300 es",
                  "SOURCE": f"https://github.com/gokayfem/glsl-studies/blob/{commit}/{rel.as_posix()}", "INPUTS": inputs}
        if sets:
            header["SET"] = sets
        (OUT / f"{name}.fs").write_text("/*" + json.dumps(header, indent=1) + "*/\n" + text)
        made += 1
    # drawn black with only size, time and the listed controls (checked one per page in Chrome on
    # an M1 Pro, 2026-11-30): they want settings their headers do not give
    (OUT / "browser.json").write_text(json.dumps({"skip": {n: "draws black with the default settings" for n in BLANK}}, indent=1) + "\n")
    for doc in ("LICENSE", "THIRD_PARTY_NOTICES.md", "credit.md"):
        shutil.copy(SRC / doc, OUT / doc)
    (OUT / "pack.json").write_text(json.dumps({
        "name": "GLSL studies", "author": "gokayfem", "licence": "MIT (LICENSE; helper notices in THIRD_PARTY_NOTICES.md and credit.md)",
        "source": f"https://github.com/gokayfem/glsl-studies (commit {commit})",
        "about": "Procedural studies drawn entirely in the shader: metals, minerals, textiles, fur, leaves, terrain, ice, liquids, "
                 "clouds and more, each a WebGL2 picture generator. Use them as backgrounds, or bake one to a texture and make "
                 "PBR maps from it."}, indent=1) + "\n")
    print(f"{made} studies -> {OUT}")


if __name__ == "__main__":
    main()
