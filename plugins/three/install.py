"""Download three.js (MIT) for model-made 3D pages and the Scene editor into plugins/three/installed/.

    .venv/bin/python plugins/three/install.py          # everything (keeps the HDRs)
    .venv/bin/python plugins/three/install.py --lit    # only the Lit render's copy (installed/lit/)

Pages written by the GLB coder tool load three.js from a CDN; the tool points them here
instead (served at /pages/lib/three/), so they run offline and load no code from outside.
The npm tarball is checked against the registry's sha512 before anything is kept. Only
build/ and examples/jsm/ (the add-ons: controls, exporters, loaders...) are extracted.
Nothing here is committed (installed/ is in .gitignore).

The Scene editor (Edit section) is three.js's own editor (editor/ in the three.js repository,
MIT, same release): its files come from GitHub at the release's tag, each checked against the
git hash GitHub lists for it. Two libraries it imports from a CDN are fetched from npm
instead (sha512-checked): three-gpu-pathtracer (its Realistic render) and three-mesh-bvh.

The Lit render (installed/lit/) is a second, newer three.js (WebGPU) with directed-lighting (MIT,
directed-games/directed-lighting): sky, sun shadows, fog, light shafts and look presets for a
still of the scene. It needs three r187, so it has its own copy and its own frame page; the kit
is not on npm, so its src/ comes from GitHub at a pinned commit, every file checked against the
git hash GitHub lists for it.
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
LIT_THREE = "0.187.0"
LIT_VENDOR = {"three-mesh-bvh": "0.9.18", "three-gpu-pathtracer": "0.0.28"}
LIT_KIT = ("directed-games/directed-lighting", "67a60d258eb33915ed08e568e1baa8017a6eb370")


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


def github(repo, ref, prefixes, dest, strip=""):
    """Files of a GitHub repository at a tag or commit, each checked against its git hash."""
    tree = json.loads(get(f"https://api.github.com/repos/{repo}/git/trees/{ref}?recursive=1"))
    if tree.get("truncated"):
        sys.exit("GitHub sent a shortened file list; nothing kept")
    files = [x for x in tree["tree"] if x["type"] == "blob" and x["path"].startswith(prefixes)]
    for x in files:
        data = get(f"https://raw.githubusercontent.com/{repo}/{ref}/{urllib.parse.quote(x['path'])}")
        if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != x["sha"]:
            sys.exit(f"{x['path']} does not match its git hash; stopped")
        out = dest / x["path"].removeprefix(strip)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
    return len(files)


def editor(dest):
    """three.js's editor/ folder at the release tag."""
    return github("mrdoob/three.js", TAG, ("editor/",), dest)


def lit(dest):
    """three.js r187 with directed-lighting and its two optional ray-tracing libraries."""
    unpack(npm("three", LIT_THREE), KEEP, dest / "three")
    for name, version in LIT_VENDOR.items():
        unpack(npm(name, version), ("package/build/", "package/src/", "package/LICENSE", "package/package.json"), dest / name)
    repo, commit = LIT_KIT
    github(repo, commit, ("src/", "LICENSE", "schemas/"), dest / "directed-lighting")
    return {"lit-three": LIT_THREE, "directed-lighting": commit} | {f"lit-{k}": v for k, v in LIT_VENDOR.items()}


def install_lit():
    dest = OUT / "lit"
    if dest.exists():
        shutil.rmtree(dest)
    record = OUT / "installed.json"
    kept = json.loads(record.read_text()) if record.exists() else {}
    record.write_text(json.dumps(kept | lit(dest)))
    size = sum(f.stat().st_size for f in dest.rglob("*") if f.is_file())
    print(f"Lit render (three.js {LIT_THREE}, directed-lighting): {size / 1e6:.1f} MB in {dest}")


def main():
    if "--lit" in sys.argv:
        return install_lit()
    three = npm("three", VERSION)
    hdri = OUT / "hdri"
    keep_hdri = hdri.exists() and shutil.move(str(hdri), str(HERE / ".hdri-kept"))
    if OUT.exists():
        shutil.rmtree(OUT)
    unpack(three, KEEP, OUT)
    count = editor(OUT)
    if keep_hdri:
        shutil.move(str(HERE / ".hdri-kept"), str(hdri))
    for name, version in VENDOR.items():
        unpack(npm(name, version), ("package/build/", "package/LICENSE"), OUT / "vendor" / name)
    extra = lit(OUT / "lit")
    (OUT / "installed.json").write_text(json.dumps({"three": VERSION, "editor": TAG, "editor_files": count} | VENDOR | extra))
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"three.js {VERSION}: {size / 1e6:.1f} MB in {OUT}")


if __name__ == "__main__":
    main()
