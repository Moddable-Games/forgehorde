"""Skills over MCP (extension io.modelcontextprotocol/skills, SEP-2640).

ForgeHorde serves its own how-to guidance next to its tools: each folder in
`skills/` holds a SKILL.md (YAML frontmatter with name and description) and
optional supporting files. Clients that speak the extension call skills/list
and skills/get and read the files with resources/read at skill://<name>/<path>;
clients that do not get the same files through two ordinary tools
(list_skills, read_skill), added in mcp_server.py.

Some files are generated when the skills load (GENERATED below), so they
always match the installed tools. Every manifest carries each file's size and
SHA-256 digest computed from the exact bytes served.
"""
import hashlib
import json
from pathlib import Path

import yaml
from mcp_types import PaginatedRequestParams, RequestParams

from mcp.server.extension import Extension, MethodBinding, ResourceBinding
from mcp.server.mcpserver.resources import TextResource
from mcp.shared.exceptions import MCPError

ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = ROOT / "skills"
TOOLS_DIR = ROOT / "tools"
EXTENSION_ID = "io.modelcontextprotocol/skills"
TTL_MS = 300_000
INVALID_PARAMS = -32602


def _licence_table() -> str:
    """references/licences.md for publishing-licences: one row per tool, from its tool.json."""
    rows = []
    for f in sorted(TOOLS_DIR.glob("*/tool.json")):
        t = json.loads(f.read_text())
        model = t.get("model_name") or t.get("model") or ""
        licence = (t.get("licence") or "not recorded").replace("|", "/").replace("\n", " ")
        rows.append(f"| `{t['id']}` | {t.get('name', '')} | {str(model).replace('|', '/')} | {licence} |")
    return ("# Licences by tool\n\nBuilt from each tool's own record (tools/<id>/tool.json) when ForgeHorde loads its skills.\n\n"
            "| Tool | Name | Model | Licence |\n|---|---|---|---|\n" + "\n".join(rows) + "\n")


GENERATED = {"publishing-licences": {"references/licences.md": _licence_table}}

MIME = {".md": "text/markdown", ".txt": "text/plain", ".json": "application/json", ".py": "text/x-python"}


class Skill:
    def __init__(self, folder: Path):
        self.name = folder.name
        self.files: dict[str, str] = {}
        for f in sorted(folder.rglob("*")):
            if f.is_file() and not f.name.startswith("."):
                self.files[f.relative_to(folder).as_posix()] = f.read_text()
        for rel, make in GENERATED.get(self.name, {}).items():
            self.files[rel] = make()
        text = self.files.get("SKILL.md", "")
        if not text.startswith("---\n"):
            raise ValueError(f"skills/{self.name}/SKILL.md must begin with YAML frontmatter")
        self.frontmatter = yaml.safe_load(text.split("---\n", 2)[1]) or {}
        if self.frontmatter.get("name") != self.name or not self.frontmatter.get("description"):
            raise ValueError(f"skills/{self.name}/SKILL.md needs name: {self.name} and a description")

    def uri(self, rel: str = "SKILL.md") -> str:
        return f"skill://{self.name}/{rel}"

    def entry(self) -> dict:
        manifest = []
        for rel, text in self.files.items():
            data = text.encode()
            manifest.append({"uri": self.uri(rel), "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
                             "size": len(data)})
        return {"uri": self.uri(), "frontmatter": self.frontmatter, "resources": manifest}


def load() -> dict[str, Skill]:
    """Every valid skill; a broken one is logged and left out so the server still starts."""
    out = {}
    for d in sorted(SKILLS_DIR.iterdir()) if SKILLS_DIR.is_dir() else []:
        if (d / "SKILL.md").is_file():
            try:
                out[d.name] = Skill(d)
            except Exception as e:
                print(f"skills: left out {d.name}: {e}")
    return out


SKILLS = load()


def find(uri: str) -> tuple[Skill, str]:
    """The skill and file a skill:// URI names; -32602 for anything we do not serve."""
    if uri.startswith("skill://"):
        name, _, rel = uri[len("skill://"):].partition("/")
        skill = SKILLS.get(name)
        if skill and rel in skill.files:
            return skill, rel
    raise MCPError(INVALID_PARAMS, f"unknown skill or file: {uri}")


class SkillGetParams(RequestParams):
    uri: str


def _complete(**fields) -> dict:
    return {"resultType": "complete", **fields, "ttlMs": TTL_MS, "cacheScope": "private"}


async def _skills_list(ctx, params: PaginatedRequestParams) -> dict:
    return _complete(skills=[s.entry() for s in SKILLS.values()])


async def _skills_get(ctx, params: SkillGetParams) -> dict:
    skill, rel = find(params.uri)
    if rel != "SKILL.md":
        raise MCPError(INVALID_PARAMS, f"not a SKILL.md: {params.uri}")
    return _complete(skill=skill.entry())


class Skills(Extension):
    identifier = EXTENSION_ID

    def settings(self) -> dict:
        return {}   # no resources/directory/read

    def methods(self):
        return (MethodBinding("skills/list", PaginatedRequestParams, _skills_list),
                MethodBinding("skills/get", SkillGetParams, _skills_get))

    def resources(self):
        out = []
        for skill in SKILLS.values():
            for rel, text in skill.files.items():
                out.append(ResourceBinding(TextResource(
                    uri=skill.uri(rel), name=f"{skill.name}/{rel}", text=text,
                    mime_type=MIME.get(Path(rel).suffix, "text/plain"),
                    description=skill.frontmatter["description"] if rel == "SKILL.md" else None)))
        return out
