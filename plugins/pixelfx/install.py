"""Download pixelfx (MIT, https://github.com/patch-gg/pixelfx) into plugins/pixelfx/installed/.

    .venv/bin/python plugins/pixelfx/install.py

244 pixel-art effects as small JavaScript files. The Sprite editor runs them in a sandboxed
frame (plugins/pixelfx/host, served at /pixelfx/), never in ForgeHorde's own origin. Pinned
to one commit; only src/, LICENSE and NOTICE.md are kept (the gallery's font is not MIT and
is left out). Nothing here is committed (installed/ is in .gitignore).
"""
import hashlib
import io
import json
import shutil
import tarfile
import urllib.request
from pathlib import Path

COMMIT = "5294518ce7c72e48b6100a744596e0acf57f2826"
URL = f"https://codeload.github.com/patch-gg/pixelfx/tar.gz/{COMMIT}"
HERE = Path(__file__).resolve().parent
OUT = HERE / "installed"
AGENT = {"User-Agent": "ForgeHorde-plugin-installer"}


def main():
    with urllib.request.urlopen(urllib.request.Request(URL, headers=AGENT), timeout=120) as r:
        tarball = r.read()
    if OUT.exists():
        shutil.rmtree(OUT)
    kept = 0
    with tarfile.open(fileobj=io.BytesIO(tarball), mode="r:gz") as t:
        for m in t.getmembers():
            rel = m.name.split("/", 1)[1] if "/" in m.name else ""
            if not m.isfile() or ".." in rel or not (rel.startswith("src/") or rel in ("LICENSE", "NOTICE.md")):
                continue
            dest = OUT / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(t.extractfile(m).read())
            kept += 1
    (OUT / "installed.json").write_text(json.dumps({"pixelfx": COMMIT, "sha256": hashlib.sha256(tarball).hexdigest()}))
    print(f"pixelfx {COMMIT[:7]}: {kept} files in {OUT}")


if __name__ == "__main__":
    main()
