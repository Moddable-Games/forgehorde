"""Download HDR lighting for the Scene editor from Poly Haven into plugins/three/installed/hdri/.

    .venv/bin/python plugins/three/hdri.py

Poly Haven's HDRIs are CC0 (free for any use). Their API is free for any purpose, asks for a
unique User-Agent and for users to be told the assets came from Poly Haven (the Scene editor's
lighting menu says so). Each file is checked against the md5 the API lists for it. The list
below is chosen for District 42: night streets and stations, plus two neutral studios for
judging a material on its own. Nothing here is committed (installed/ is in .gitignore).
"""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent / "installed" / "hdri"
AGENT = {"User-Agent": "ForgeHorde-scene-editor-installer"}
SIZE = "2k"
CHOSEN = [
    ("shanghai_bund", "Shanghai Bund (city night, neon)"),
    ("cobblestone_street_night", "Cobblestone street at night"),
    ("neuer_zollhof", "Neuer Zollhof (towers at night)"),
    ("modern_buildings_night", "Modern buildings at night"),
    ("rooftop_night", "Rooftop at night"),
    ("metro_noord", "Metro station (indoor)"),
    ("dresden_station_night", "Station hall at night (indoor)"),
    ("studio_small_09", "Small studio (neutral)"),
    ("christmas_photo_studio_04", "Photo studio, soft"),
]


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=300) as r:
        return r.read()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    listed = []
    for asset, label in CHOSEN:
        dest = OUT / f"{asset}.hdr"
        try:
            info = json.loads(get(f"https://api.polyhaven.com/files/{asset}"))["hdri"][SIZE]["hdr"]
        except Exception as e:   # an asset renamed or gone: skip it, keep the rest
            print(f"{asset}: not found ({e})", file=sys.stderr)
            continue
        if not dest.exists() or hashlib.md5(dest.read_bytes()).hexdigest() != info["md5"]:
            data = get(info["url"])
            if hashlib.md5(data).hexdigest() != info["md5"]:
                sys.exit(f"{asset}: download does not match Poly Haven's md5; stopped")
            dest.write_bytes(data)
        listed.append({"id": asset, "label": label, "size": SIZE,
                       "source": f"https://polyhaven.com/a/{asset}", "licence": "CC0"})
        print(f"{asset}: {dest.stat().st_size / 1e6:.1f} MB")
    (OUT / "hdri.json").write_text(json.dumps({"from": "Poly Haven", "items": listed}, indent=1))


if __name__ == "__main__":
    main()
