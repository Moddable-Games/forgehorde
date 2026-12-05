#!/usr/bin/env python3
"""Install an ISF pack from a URL into plugins/isf/<name>, for this machine only.

    .venv/bin/python plugins/isf/install.py <url> [--name NAME] [--licence TEXT] [--path SUBFOLDER]
    .venv/bin/python plugins/isf/install.py --list
    .venv/bin/python plugins/isf/install.py --remove NAME

The URL can be a GitHub repository (https://github.com/<owner>/<repo>, optionally
/tree/<branch>/<folder>), a .zip archive, or one .fs file.

Only ISF files are taken: .fs files whose first comment is an ISF JSON header, the .vs
beside them and .png/.jpg pictures (IMPORTED inputs). Nothing else in the download is
kept or run. Files are flattened into the pack folder (the editors read one level).

The licence is recorded in the pack's pack.json: the GitHub licence (read through the
GitHub API), else the first line of a LICENSE/COPYING file in the download, else
"none found: do not redistribute". --licence overrides it (say where you read it).
pack.json also records the URL, the date and `"installed": true`.

Installed packs are never committed: plugins/isf/.gitignore keeps every folder out of
the repository except the bundled packs. After installing, run check.js (see
plugins/README.md) and list what fails in the pack's browser.json "skip".
"""
import argparse
import io
import json
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUNDLED = {"forgehorde", "vidvox", "glsl-studies"}   # committed packs: never replaced or removed here
NAME = re.compile(r"[^A-Za-z0-9 _.+()-]")
KEEP = {".fs", ".vs", ".png", ".jpg"}
MAX_FILE = 8 * 1024 * 1024
MAX_TOTAL = 300 * 1024 * 1024
UA = {"User-Agent": "forgehorde-isf-install"}


def clean(name):
    return NAME.sub("", name).strip()[:80]


def fetch(url, limit=MAX_TOTAL):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise SystemExit(f"{url} is over {limit // 1024 // 1024} MB")
    return data


def is_isf(text):
    m = re.match(r"\s*/\*(.*?)\*/", text, re.S)
    if not m:
        return False
    try:
        json.loads(re.sub(r",(\s*[}\]])", r"\1", m.group(1)))
        return True
    except ValueError:
        return False


def github(url):
    """(zip url, folder inside the archive or "", owner/repo, default name) for a GitHub URL, else None."""
    u = urllib.parse.urlparse(url)
    if u.netloc != "github.com":
        return None
    parts = [p for p in u.path.split("/") if p]
    if len(parts) < 2:
        raise SystemExit("a GitHub URL needs an owner and a repository")
    owner, repo = parts[0], parts[1].removesuffix(".git")
    branch, folder = None, ""
    if len(parts) > 3 and parts[2] == "tree":
        branch, folder = parts[3], "/".join(parts[4:])
    if not branch:
        info = json.loads(fetch(f"https://api.github.com/repos/{owner}/{repo}", 1_000_000))
        branch = info["default_branch"]
    return f"https://codeload.github.com/{owner}/{repo}/zip/refs/heads/{branch}", folder, f"{owner}/{repo}", repo


def github_licence(slug):
    try:
        info = json.loads(fetch(f"https://api.github.com/repos/{slug}/license", 1_000_000))
    except Exception:
        return None
    spdx = (info.get("license") or {}).get("spdx_id")
    if spdx and spdx != "NOASSERTION":
        return f"{spdx} (GitHub licence API, {info.get('path', 'LICENSE')})"
    return None


def licence_from_files(names, read):
    for n in sorted(names, key=len):
        base = n.rsplit("/", 1)[-1].upper()
        if base.startswith(("LICENSE", "LICENCE", "COPYING")):
            first = next((l.strip() for l in read(n).decode(errors="replace").splitlines() if l.strip()), "")
            return f"{first[:120]} (first line of {base})"
    return None


def install(url, name=None, licence=None, path=""):
    gh = github(url)
    files, found_licence = {}, None
    if gh or url.lower().endswith(".zip"):
        zip_url, folder, slug, default = gh if gh else (url, "", None, Path(urllib.parse.urlparse(url).path).stem)
        folder = (path or folder).strip("/")
        archive = zipfile.ZipFile(io.BytesIO(fetch(zip_url)))
        names = [i.filename for i in archive.infolist() if not i.is_dir()]
        # GitHub archives put everything under "<repo>-<branch>/"
        top = names[0].split("/", 1)[0] + "/" if gh and names else ""
        found_licence = (github_licence(slug) if slug else None) or licence_from_files(names, archive.read)
        for info in archive.infolist():
            inner = info.filename[len(top):] if info.filename.startswith(top) else info.filename
            if info.is_dir() or (folder and not inner.startswith(folder + "/")) or ".." in inner.split("/"):
                continue
            ext = Path(inner).suffix.lower()
            if ext in KEEP and info.file_size <= MAX_FILE:
                files.setdefault(Path(inner).name, archive.read(info))
        name = name or default
    elif url.lower().endswith(".fs"):
        files[Path(urllib.parse.urlparse(url).path).name] = fetch(url, MAX_FILE)
        name = name or Path(urllib.parse.urlparse(url).path).stem
    else:
        raise SystemExit("give a GitHub repository, a .zip or a .fs URL")

    name = clean(name or "")
    if not name or name in BUNDLED or name.startswith("."):
        raise SystemExit(f"pick another --name (not {name!r}: bundled packs are never replaced)")
    effects = {}
    for fname, data in files.items():
        if fname.lower().endswith(".fs") and is_isf(data.decode(errors="replace")):
            effects[fname] = data
    if not effects:
        raise SystemExit("no ISF effects found (.fs files with a JSON header)")
    stems = {Path(f).stem for f in effects}
    keep = dict(effects)
    for fname, data in files.items():   # a .vs beside a kept .fs, and pictures for IMPORTED inputs
        ext = Path(fname).suffix.lower()
        if (ext == ".vs" and Path(fname).stem in stems) or ext in (".png", ".jpg"):
            keep[fname] = data

    out = HERE / name
    if out.exists():
        shutil.rmtree(out)
    out.mkdir()
    for fname, data in keep.items():
        stem = clean(Path(fname).stem)
        if stem:
            (out / f"{stem}{Path(fname).suffix.lower()}").write_bytes(data)
    recorded = licence or found_licence or "none found: do not redistribute"
    meta = {"name": name, "author": slug.split("/")[0] if gh else "", "licence": recorded, "source": url,
            "about": f"Installed from {url} on {time.strftime('%Y-%m-%d')} for local use only; not redistributed.",
            "installed": True, "installed_on": time.strftime("%Y-%m-%d"),
            "licence_given": bool(licence)}
    (out / "pack.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(f"{name}: {len(effects)} effects, {len(keep) - len(effects)} other files, licence: {recorded}")
    print(f"in {out.relative_to(HERE.parents[1])}; run check.js and list failures in browser.json \"skip\"")
    return out


def listing():
    for d in sorted(p for p in HERE.iterdir() if p.is_dir()):
        meta = json.loads((d / "pack.json").read_text()) if (d / "pack.json").exists() else {}
        kind = "bundled" if d.name in BUNDLED else "installed" if meta.get("installed") else "local"
        print(f"{d.name}: {len(list(d.glob('*.fs')))} effects, {kind}, licence: {meta.get('licence', '?')}")


def remove(name):
    d = HERE / clean(name)
    if d.name in BUNDLED or not d.is_dir():
        raise SystemExit(f"no installed pack {name!r} (bundled packs are never removed here)")
    shutil.rmtree(d)
    print(f"removed {d.name}")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("url", nargs="?")
    a.add_argument("--name")
    a.add_argument("--licence", help="override the licence found (say where you read it)")
    a.add_argument("--path", default="", help="only this folder of the repository or archive")
    a.add_argument("--list", action="store_true")
    a.add_argument("--remove")
    args = a.parse_args()
    if args.list:
        listing()
    elif args.remove:
        remove(args.remove)
    elif args.url:
        install(args.url, args.name, args.licence, args.path)
    else:
        a.print_help()
        sys.exit(1)
