# AGENTS.md

For coding agents (Codex, Aider, Continue and others) working in or with ForgeHorde.

## What this is

ForgeHorde is a local console for the models and tools on one Mac: chat with local LLMs (Ollama, MLX), compare and benchmark them, run tool plug-ins (voices, image cut-outs, art checks, vision, SDXL, Whisper voice checks) as queued jobs, and score models on evaluation sets. Everything runs on this machine; nothing is sent to a hosted model.

## Using it from an agent

Start it with `bin/forge`; it serves `http://127.0.0.1:8765`.

| Route | Docs |
|---|---|
| REST API, live reference at `/api/docs` | `docs/API.md` |
| MCP over streamable HTTP at `/mcp` | `docs/MCP.md` |
| OpenAI-compatible `/v1` (chat completions, models) | `docs/API.md`, last section |
| Machine-readable index | `/llms.txt` |

Every call needs `Authorization: Bearer <key>`. Keys are scoped (`chat`, `run-tools`, `read-outputs`, `admin`), made with `bin/forge-key new <agent> <scopes> --quiet` and kept in the macOS Keychain as `forge-agent-<agent>`. Read a key inline where it is used and never write it to a file, log, issue or commit.

Anything that needs the owner's say (a review, a decision) goes to `POST /api/reviews` and shows on the Jobs page under Waiting on you; read the answer back from `GET /api/reviews`. Agents cannot decide reviews.

Over MCP, read the skills first (`list_skills`, or the Skills extension), and prefer Code Mode (`execute`) for anything that chains several tools: one script, with only its result coming back.

Heavy jobs (anything loading a model of a few GB) run one at a time on a 16 GB machine; light jobs have their own lane. Queue work rather than running models beside a job.

## Working on the code

| Path | What |
|---|---|
| `server/forge/` | FastAPI server: routes, jobs and lanes, backends, tools, bench, corpus, retrieval, evals, OpenAI endpoint, MCP |
| `js/`, `css/`, `index.html` | the browser UI (ES modules, no build step) |
| `tools/<id>/` | tool plug-ins: `tool.json` + `run.py`, see `docs/PLUGINS.md` |
| `catalog/` | data: bench tasks, corpora sources, evaluation sets, design presets; roadmap and research are in docs/ROADMAP.md and docs/RESEARCH.md, open work in GitHub issues |
| `bin/` | start script, key tool, corpus and eval scripts, `forge-copy` (copy an output with its provenance) |
| `skills/` | guidance served over MCP as skills (`SKILL.md` + files); quote descriptions with colons |
| `tools/code-mode/` | the Code Mode sandbox (QuickJS in WebAssembly; `npm install` there) |
| `data/` | runtime state (jobs, outputs, keys, logs); never committed |

Rules:
- Only local, open models and tools. Check the licence before adding one, and record it in the tool's `tool.json`.
- Code from outside (a new model's loader, `trust_remote_code`) runs sandboxed first.
- No inline styles or scripts in HTML; colours and sizes come from tokens in `css/`.
- Bump the version with `./bump.sh patch` before a release commit; update the README changelog in the same commit.
