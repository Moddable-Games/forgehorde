"""Download three.js (MIT) for model-made 3D pages and the Scene editor into plugins/three/installed/.

    .venv/bin/python plugins/three/install.py

Pages written by the GLB coder tool load three.js from a CDN; the tool points them here
instead (served at /pages/lib/three/), so they run offline and load no code from outside.
The npm tarball is checked against the registry's sha512 before anything is kept. Only
build/ and examples/jsm/ (the add-ons: controls, exporters, loaders...) are extracted.
Nothing here is committed (installed/ is in .gitignore).

The Scene editor (Edit section) is three.js's own editor (editor/ in the three.js repository,
MIT, same release): its files come from GitHub at the release's tag, each checked against the
git hash GitHub lists for it. Two libraries it imports from a CDN are fetched from npm
instead (sha512-checked): three-gpu-pathtracer (its Realistic render) and three-mesh-bvh.
"""
import base64
import hashlib
import io
import json
import shutil
import sys
import tarfile
import urllib.parse
import urllib.request
from pathlib import Path

VERSION = "0.169.0"
HERE = Path(__file__).resolve().parent
OUT = HERE / "installed"
AGENT = {"User-Agent": "ForgeHorde-plugin-installer"}
KEEP = ("package/build/", "package/examples/jsm/", "package/LICENSE")
TAG = "r" + VERSION.split(".")[1]   # 0.169.0 -> r169
# the editor's CDN imports, at the versions its index.html names for this release
VENDOR = {"three-gpu-pathtracer": "0.0.23", "three-mesh-bvh": "0.7.4"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=120) as r:
        return r.read()


def npm(name, version):
    """The package's tarball from npm, checked against the registry's sha512."""
    meta = json.loads(get(f"https://registry.npmjs.org/{name}/{version}"))
    algo, digest = meta["dist"]["integrity"].split("-", 1)
    tarball = get(meta["dist"]["tarball"])
    if algo != "sha512" or hashlib.sha512(tarball).digest() != base64.b64decode(digest):
        sys.exit(f"{name} tarball does not match the registry's checksum; nothing kept")
    return tarfile.open(fileobj=io.BytesIO(tarball), mode="r:gz")


def unpack(tar, keep, dest_root):
    for m in tar.getmembers():
        if not m.isfile() or not m.name.startswith(keep) or ".." in m.name:
            continue
        dest = dest_root / m.name.removeprefix("package/")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(tar.extractfile(m).read())


def editor(dest):
    """three.js's editor/ folder at the release tag, every file checked against its git hash."""
    tree = json.loads(get(f"https://api.github.com/repos/mrdoob/three.js/git/trees/{TAG}?recursive=1"))
    if tree.get("truncated"):
        sys.exit("GitHub sent a shortened file list; nothing kept")
    files = [x for x in tree["tree"] if x["type"] == "blob" and x["path"].startswith("editor/")]
    for x in files:
        data = get(f"https://raw.githubusercontent.com/mrdoob/three.js/{TAG}/{urllib.parse.quote(x['path'])}")
        if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != x["sha"]:
            sys.exit(f"{x['path']} does not match its git hash; stopped")
        out = dest / x["path"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
    return len(files)


def main():
    three = npm("three", VERSION)
    if OUT.exists():
        shutil.rmtree(OUT)
    unpack(three, KEEP, OUT)
    count = editor(OUT)
    for name, version in VENDOR.items():
        unpack(npm(name, version), ("package/build/", "package/LICENSE"), OUT / "vendor" / name)
    (OUT / "installed.json").write_text(json.dumps({"three": VERSION, "editor": TAG, "editor_files": count} | VENDOR))
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"three.js {VERSION}: {size / 1e6:.1f} MB in {OUT}")


if __name__ == "__main__":
    main()
