"""Download the WAM instruments in catalogue.json into plugins/wam/installed/.

    .venv/bin/python plugins/wam/install.py            every plug-in
    .venv/bin/python plugins/wam/install.py obxd dexed  only these

Nothing downloaded here is committed (installed/ is in .gitignore): each plug-in stays
under its authors' licence, used as published. Files already present are kept, so a
rerun only fetches what is missing. Writes installed/installed.json: what is there.
"""
import concurrent.futures as cf
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "installed"
CATALOGUE = json.loads((HERE / "catalogue.json").read_text())
AGENT = {"User-Agent": "ForgeHorde-plugin-installer"}


def fetch(url, dest):
    """Download url to dest unless it is already there; returns the size."""
    if dest.exists() and dest.stat().st_size:
        return dest.stat().st_size
    dest.parent.mkdir(parents=True, exist_ok=True)
    quoted = urllib.parse.quote(url, safe=":/?&=%@")
    with urllib.request.urlopen(urllib.request.Request(quoted, headers=AGENT), timeout=60) as r:
        data = r.read()
    if not data:
        raise ValueError(f"{url} came back empty")
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return len(data)


def legacy_root():
    return OUT / "legacy"


def jobs_for(p):
    """[(url, destination)] for one plug-in."""
    base = p["base"]
    if p["api"] == "wam1":
        folder = legacy_root() / p["id"]
    else:
        folder = OUT / "wam2" / p["id"]
    names = list(p["files"]) + list(p.get("banks") or [])
    if p.get("bank_index"):   # Yoshimi: an index of banks, each a folder of instruments
        index = folder / p["bank_index"]
        fetch(base + p["bank_index"], index)
        bank_dir = Path(p["bank_index"]).parent
        for bank in json.loads(index.read_text()):
            names += [f"{bank_dir}/{bank['name']}/{inst}" for inst in bank["instruments"]]
    return [(base + n, folder / n) for n in names]


def main(wanted):
    plugins = [p for p in CATALOGUE["plugins"] if not wanted or p["id"] in wanted]
    unknown = set(wanted) - {p["id"] for p in CATALOGUE["plugins"]}
    if unknown:
        sys.exit(f"not in catalogue.json: {', '.join(sorted(unknown))}")
    shared = CATALOGUE["shared"]
    jobs = [(shared["legacy"]["base"] + f, legacy_root() / f) for f in shared["legacy"]["files"]]
    jobs.append((shared["sdk"]["url"], OUT / shared["sdk"]["to"]))
    done = {}
    for p in plugins:
        try:
            mine = jobs_for(p)
        except Exception as e:   # the bank index itself failed
            print(f"{p['id']}: {e}")
            continue
        jobs += mine
        done[p["id"]] = len(mine)
    failed = []
    total = 0
    with cf.ThreadPoolExecutor(8) as pool:
        futures = {pool.submit(fetch, url, dest): url for url, dest in jobs}
        for f in cf.as_completed(futures):
            try:
                total += f.result()
            except Exception as e:
                failed.append(f"{futures[f]}: {e}")
    for line in failed:
        print("failed:", line)
    record = OUT / "installed.json"
    have = json.loads(record.read_text()) if record.exists() else {}
    for p in plugins:
        if p["id"] in done:
            bad = [x for x in failed if x.startswith(p["base"])]
            have[p["id"]] = {"files": done[p["id"]], "failed": len(bad)}
    OUT.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps(have, indent=1) + "\n")
    print(f"{len(jobs) - len(failed)} files ({total / 1e6:.1f} MB) for {', '.join(done)}; {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
