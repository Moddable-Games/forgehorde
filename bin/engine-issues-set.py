"""Build the engine-issues evaluation set from git history.

    .venv/bin/python bin/engine-issues-set.py [--limit 40]

For each closed issue on Moddable-Games/moddable-engine, the commits whose
message cites it ("(#205)", "fixes #205") are its fix; the source files those
commits changed are the answer key. A model is given only the issue's title
and text and asked which files would change. Issues whose fix touched no
source file, more than MAX_FILES (sweeping changes no one could name), or
whose text already names half or more of the files (the answer is given), or
whose files have since moved (the answer could not be checked against today's
code), are left out. Writes catalog/eval/engine-issues.json (kind "files").
"""
import json
import re
import subprocess
import sys
from pathlib import Path

FORGE = Path(__file__).resolve().parent.parent
REPO_NAME = "Moddable-Games/moddable-engine"
SOURCE = re.compile(r"^(packages|js|scripts)/.+\.(js|mjs|ts)$")
SKIP = re.compile(r"(^|/)(test|tests|__tests__|fixtures)/|\.test\.|\.spec\.")
MAX_FILES = 6
BODY = 1500


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def main():
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 40
    cfg = json.loads((FORGE / "catalog/corpus/moddable.json").read_text())
    repo = (FORGE / cfg["root"] / "moddable-engine").resolve()
    issues = json.loads(subprocess.run(
        ["gh", "issue", "list", "-R", REPO_NAME, "--state", "closed", "--limit", "500",
         "--json", "number,title,body,closedAt"], capture_output=True, text=True, check=True).stdout)
    log = git(repo, "log", "--format=%H%x09%s%x09%b%x1e")
    cites = {}
    for entry in log.split("\x1e"):
        parts = entry.strip().split("\t", 2)
        if len(parts) < 2:
            continue
        sha, message = parts[0], " ".join(parts[1:])
        for n in set(re.findall(r"#(\d+)\b", message)):
            cites.setdefault(int(n), []).append(sha)
    tree = set(git(repo, "ls-files").split())
    items, skipped = [], {"no commit": 0, "no source file": 0, "too many files": 0, "answer in the issue": 0,
                          "file since moved": 0}
    for issue in sorted(issues, key=lambda i: i["closedAt"], reverse=True):
        shas = cites.get(issue["number"])
        if not shas:
            skipped["no commit"] += 1
            continue
        files = set()
        for sha in shas:
            files |= {f for f in git(repo, "show", "--name-only", "--format=", sha).split() if SOURCE.match(f) and not SKIP.search(f)}
        if not files:
            skipped["no source file"] += 1
            continue
        if len(files) > MAX_FILES:
            skipped["too many files"] += 1
            continue
        if not files <= tree:
            skipped["file since moved"] += 1
            continue
        body = " ".join((issue["body"] or "").split())
        text = f"{issue['title']} {body}"
        if sum(Path(f).name in text for f in files) * 2 >= len(files):
            skipped["answer in the issue"] += 1
            continue
        items.append({"id": f"engine-{issue['number']}", "issue": issue["number"],
                      "question": f"{issue['title']}\n\n{body[:BODY]}" + ("..." if len(body) > BODY else ""),
                      "files": sorted(files), "commits": [s[:9] for s in shas]})
        if len(items) >= limit:
            break
    spec = {"name": "moddable", "title": "Engine issues", "kind": "files",
            "about": "Closed moddable-engine issues: given only the issue, name the source files its fix changed "
                     "(answer key: the commits citing the issue). Right when at least half of those files are named.",
            "repo": REPO_NAME, "items": items}
    out = FORGE / "catalog/eval/engine-issues.json"
    out.write_text(json.dumps(spec, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(items)} issues -> {out.relative_to(FORGE)}; left out: {skipped}")


if __name__ == "__main__":
    main()
