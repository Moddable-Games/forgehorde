"""Clean mesh: a dense generated model (TripoSR, TRELLIS, Hunyuan...) rebuilt with fewer, tidier
faces, unwrapped, and the original's colour and surface detail baked onto it.
Reads {"inputs", "outdir"} on stdin (docs/PLUGINS.md); prints {files, data}.

The work is Blender's (blender_clean.py, run headless with factory settings): QuadriFlow or a
collapse decimate, Smart UV Project, Cycles bakes. Blender (GPL) is used as a program, not linked;
QuadriFlow is MIT. Set "blender" in forge.json if Blender is not at /Applications/Blender.app.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATES = ["/Applications/Blender.app/Contents/MacOS/Blender", shutil.which("blender") or ""]


def say(line):
    print(line, file=sys.stderr, flush=True)


def blender():
    try:
        chosen = json.loads((HERE.parents[1] / "forge.json").read_text()).get("blender")
    except (OSError, ValueError):   # no settings file: the usual places
        chosen = None
    for path in [chosen or ""] + CANDIDATES:
        if path and Path(path).is_file():
            return path
    sys.exit("Blender was not found: install it, or set \"blender\" in forge.json")


def strip(paths, out):
    """The preview shots side by side: original, clean, wireframe."""
    from PIL import Image
    shots = [Image.open(p).convert("RGB") for p in paths]
    sheet = Image.new("RGB", (sum(s.width for s in shots), max(s.height for s in shots)), (40, 40, 44))
    x = 0
    for s in shots:
        sheet.paste(s, (x, 0))
        x += s.width
    sheet.save(out, "PNG")
    for p in paths:
        Path(p).unlink(missing_ok=True)


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    outdir.mkdir(parents=True, exist_ok=True)
    settings = {"input": i["model"], "outdir": str(outdir), "faces": int(i.get("faces", 4000)),
                "method": i.get("method", "triangles"), "texture": int(i.get("texture", 1024)),
                "normals": i.get("normals", "on") == "on", "device": "gpu"}
    cfg = outdir / ".settings.json"
    cfg.write_text(json.dumps(settings))
    say(f"Blender: {settings['method']}, about {settings['faces']:,} faces, {settings['texture']} px textures")
    warnings = []
    proc = subprocess.run([blender(), "--background", "--factory-startup", "--python-exit-code", "1",
                           "--python", str(HERE / "blender_clean.py"), "--", str(cfg)],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    for line in proc.stderr.splitlines():   # our own progress lines; Blender's chatter stays out
        if line.startswith("warning: "):
            warnings.append(line[9:])
        if line and not line.startswith(("Fra:", "Info:", "Warning:", "Blender", "  ", "Read ", "/")) and "INFO" not in line:
            say(line)
    if proc.returncode != 0:
        tail = [l for l in (proc.stderr + proc.stdout).splitlines() if l.strip()][-6:]
        sys.exit("Blender stopped: " + " | ".join(tail))
    report = json.loads((outdir / ".blender.json").read_text()) | ({"warnings": warnings} if warnings else {})
    files = ["clean.glb", "basecolor.png"] + (["normal.png"] if report["normal_map"] else [])
    if report["shots"]:
        strip(report.pop("shots"), outdir / "preview.png")
        files.insert(0, "preview.png")
    else:
        report.pop("shots")
    (outdir / "stats.json").write_text(json.dumps(report, indent=1))
    for f in (cfg, outdir / ".blender.json"):
        f.unlink(missing_ok=True)
    print(json.dumps({"files": files + ["stats.json"], "data": report}))


if __name__ == "__main__":
    main()
