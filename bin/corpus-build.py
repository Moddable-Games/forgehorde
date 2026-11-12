"""Build a text corpus from local repositories, one document per file, with
where it came from and under what licence.

    .venv/bin/python bin/corpus-build.py [catalog/corpus/<name>.json]

The source list (catalog/corpus/moddable.json) names repositories under a
root folder, the files to take (glob patterns) and each source's licence.
`licence_line: true` lets a document's own "**Licence:** ..." line override
the default (rulebooks of third-party games carry their own: SRD, OGL, CC BY).

Writes data/corpus/<name>/docs.jsonl (one JSON object per document: id, repo,
path, kind, licence, visibility, commit, chars, text) and manifest.json
(counts per repository, kind and licence; files dropped and why).

Never included: agent notes and auth files (skip_names), build output and
dependencies (skip_dirs), and any file that looks like it holds a secret.
Nothing leaves this machine; the repository's visibility (public or private)
is recorded so a model trained on private text stays private.
"""
import json
import time
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

FORGE = Path(__file__).resolve().parents[1]
DATA = FORGE / "data"

SECRETS = re.compile(
    r"AKIA[0-9A-Z]{16}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\bgh[pousr]_[A-Za-z0-9]{30,}"
    r"|\bsk-[A-Za-z0-9_-]{24,}"
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"
    r"|(?i:api[_-]?key|secret|token|password)\s*[:=]\s*['\"][A-Za-z0-9_\-+/=]{24,}['\"]"
)
LICENCE_LINE = re.compile(r"^\*\*Licen[cs]e:\*\*\s*(.+?)\s*$", re.M)
NON_COMMERCIAL = re.compile(r"\bCC[ -]BY[ -]NC\b|NonCommercial", re.I)


def apply_group_licences(docs):
    """A game folder's own "**Licence:**" line (on its hub page) covers every
    page in that folder; "Attribution: ..." after it goes to its own field."""
    found = {}
    for d in docs:
        if "group" in d:
            for line in LICENCE_LINE.findall(d["text"]):
                name, _, credit = line.partition(" Attribution:")
                entry = found.setdefault(d["group"], {"licence": name.strip().rstrip("."), "attribution": ""})
                if credit and not entry["attribution"]:
                    entry["attribution"] = credit.strip().rstrip(".")
    for d in docs:
        if (g := d.pop("group", None)) in found:
            d["licence"] = found[g]["licence"]
            if found[g]["attribution"]:
                d["attribution"] = found[g]["attribution"]


def git(repo: Path, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True).stdout.strip()


def visibility(repo: Path):
    """public / private from GitHub (gh), or unknown when offline."""
    url = git(repo, "remote", "get-url", "origin")
    m = re.search(r"github\.com[:/](.+?)(?:\.git)?$", url)
    if not m:
        return "unknown"
    run = subprocess.run(["gh", "repo", "view", m.group(1), "--json", "visibility", "-q", ".visibility"],
                         capture_output=True, text=True)
    return run.stdout.strip().lower() or "unknown"


def tracked(repo: Path):
    """Files git tracks (so ignored build output and local notes never get in)."""
    return [Path(p) for p in git(repo, "ls-files").splitlines()]


def glob_regex(pattern: str):
    """A path glob as a regex: ** spans folders (or none), * stays inside one."""
    out = ""
    for part in re.split(r"(\*\*/|\*)", pattern):
        out += "(?:.*/)?" if part == "**/" else "[^/]*" if part == "*" else re.escape(part)
    return re.compile(out + r"\Z")


def wanted(path: Path, patterns, skip_names, skip_dirs):
    if path.name in skip_names or any(part in skip_dirs for part in path.parts):
        return False
    return any(glob_regex(p).match(path.as_posix()) for p in patterns)


def build(config_path: Path):
    cfg = json.loads(config_path.read_text())
    root = (FORGE / cfg["root"]).resolve()
    out = DATA / "corpus" / cfg["name"]
    out.mkdir(parents=True, exist_ok=True)
    skip_names, skip_dirs = set(cfg["skip_names"]), set(cfg["skip_dirs"])
    seen, dropped, docs = set(), Counter(), []
    repos = {}
    for src in cfg["sources"]:
        repo = root / src["repo"]
        if not (repo / ".git").exists():
            sys.exit(f"no git repository at {repo}")
        if src["repo"] not in repos:
            repos[src["repo"]] = {"commit": git(repo, "rev-parse", "--short", "HEAD"),
                                  "visibility": visibility(repo), "files": tracked(repo)}
        info = repos[src["repo"]]
        for rel in info["files"]:
            key = f"{src['repo']}/{rel}"
            if key in seen or not wanted(rel, src["include"], skip_names, skip_dirs):
                continue
            seen.add(key)
            try:
                text = (repo / rel).read_text(encoding="utf-8")
            except (UnicodeDecodeError, FileNotFoundError):
                dropped["unreadable"] += 1
                continue
            if not text.strip():
                dropped["empty"] += 1
                continue
            if len(text) > cfg["max_chars"]:
                dropped["too long (generated?)"] += 1
                continue
            if SECRETS.search(text):
                dropped["looks like it holds a secret"] += 1
                print(f"  dropped (secret pattern): {key}", file=sys.stderr)
                continue
            doc = {"id": key, "repo": src["repo"], "path": str(rel), "kind": src["kind"],
                   "licence": src["licence"], "visibility": info["visibility"], "commit": info["commit"],
                   "chars": len(text), "text": text}
            if NON_COMMERCIAL.search(text):
                doc["flags"] = ["mentions a non-commercial (NC) source licence"]
            if src.get("licence_line"):
                doc["group"] = "/".join(rel.parts[:src.get("group_depth", 2)])
            docs.append(doc)
    apply_group_licences(docs)
    with (out / "docs.jsonl").open("w") as f:
        for d in docs:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    count = lambda field: dict(Counter(d[field] for d in docs).most_common())
    manifest = {
        "name": cfg["name"], "documents": len(docs), "chars": sum(d["chars"] for d in docs),
        "repos": {r: {"commit": i["commit"], "visibility": i["visibility"],
                      "documents": sum(1 for d in docs if d["repo"] == r),
                      "chars": sum(d["chars"] for d in docs if d["repo"] == r)} for r, i in repos.items()},
        "kinds": count("kind"), "licences": count("licence"), "dropped": dict(dropped),
        "flagged": {d["id"]: d["flags"] for d in docs if d.get("flags")},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    with (out / "history.jsonl").open("a") as f:   # one line per build, for the Overview's history
        f.write(json.dumps({"at": time.time(), "documents": manifest["documents"], "chars": manifest["chars"],
                            "repos": {r: i["commit"] for r, i in manifest["repos"].items()}}) + "\n")
    return manifest


if __name__ == "__main__":
    config = Path(sys.argv[1]) if sys.argv[1:] else FORGE / "catalog" / "corpus" / "moddable.json"
    print(json.dumps(build(config), indent=1, ensure_ascii=False))
