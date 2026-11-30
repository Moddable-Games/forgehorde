"""Downloads PBRify Remix 1.7.2 (Kim2091, CC0: trained only on ambientCG's CC0 textures) for the
pbr-maps tool into .cache/models/pbrify/, from the project's GitHub release.

  .venv/bin/python tools/pbr-maps/fetch_pbrify.py

Also needs `spandrel` (MIT, loads the models) in the runtime the tool runs with.
"""
import hashlib
import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://github.com/Kim2091/PBRify_Remix/releases/download/v1.7.2/PBRify_Remix-1.7.2.zip"
SIZE = 116606222   # bytes, from the GitHub release listing (2026-11-29)
DEST = Path(__file__).resolve().parents[2] / ".cache" / "models" / "pbrify"


def main():
    if (DEST / "PBRify_Remix-1.7.2" / "Models" / "1x-PBRify_NormalV3.pth").exists():
        print("already installed in", DEST)
        return
    req = urllib.request.Request(URL, headers={"User-Agent": "ForgeHorde-pbr-maps-installer"})
    data = urllib.request.urlopen(req, timeout=300).read()
    if len(data) != SIZE:
        raise SystemExit(f"unexpected download size {len(data)} (expected {SIZE}); nothing installed")
    DEST.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if ".." in name or name.startswith("/"):
                raise SystemExit(f"refusing odd path in the archive: {name}")
        z.extractall(DEST)
    print("installed in", DEST, "sha256", hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
