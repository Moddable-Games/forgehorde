"""Download three.js (MIT) for model-made 3D pages into plugins/three/installed/.

    .venv/bin/python plugins/three/install.py

Pages written by the GLB coder tool load three.js from a CDN; the tool points them here
instead (served at /pages/lib/three/), so they run offline and load no code from outside.
The npm tarball is checked against the registry's sha512 before anything is kept. Only
build/ and examples/jsm/ (the add-ons: controls, exporters, loaders...) are extracted.
Nothing here is committed (installed/ is in .gitignore).
"""
import base64
import hashlib
import io
import json
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

VERSION = "0.169.0"
HERE = Path(__file__).resolve().parent
OUT = HERE / "installed"
AGENT = {"User-Agent": "ForgeHorde-plugin-installer"}
KEEP = ("package/build/", "package/examples/jsm/", "package/LICENSE")


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=120) as r:
        return r.read()


def main():
    meta = json.loads(get(f"https://registry.npmjs.org/three/{VERSION}"))
    algo, digest = meta["dist"]["integrity"].split("-", 1)
    tarball = get(meta["dist"]["tarball"])
    if algo != "sha512" or hashlib.sha512(tarball).digest() != base64.b64decode(digest):
        sys.exit("three.js tarball does not match the registry's checksum; nothing kept")
    if OUT.exists():
        shutil.rmtree(OUT)
    with tarfile.open(fileobj=io.BytesIO(tarball), mode="r:gz") as t:
        for m in t.getmembers():
            if not m.isfile() or not m.name.startswith(KEEP) or ".." in m.name:
                continue
            dest = OUT / m.name.removeprefix("package/")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(t.extractfile(m).read())
    (OUT / "installed.json").write_text(json.dumps({"three": VERSION}))
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"three.js {VERSION}: {size / 1e6:.1f} MB in {OUT}")


if __name__ == "__main__":
    main()
