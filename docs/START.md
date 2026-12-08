# Getting started

ForgeHorde is a local console for the models and tools on this machine: chat with local LLMs, compare coding models on the same task, run tools such as voices, and let agents do the same through a REST API or MCP.

## Run it

1. Get the code: `git clone https://github.com/Moddable-Games/forgehorde.git` and `cd forgehorde`, then follow the install steps in the README.
2. Ollama runs as a background service: `brew services start ollama` (once; it starts with the Mac after that).
3. Start ForgeHorde from the project folder: `bin/forge`
4. Open http://127.0.0.1:8765

The browser on this machine is signed in as the owner automatically. Anything else needs a key (see Keys).

To restart, press Ctrl-C in the terminal running `bin/forge` and run it again (or `kill $(lsof -tiTCP:8765 -sTCP:LISTEN)` if it has no terminal). Restart after any change in `server/`; `bin/forge --reload` does it on every save. Wait until the Jobs page shows both lanes idle: a running job starts again from the beginning after a restart, while queued jobs keep their place.

## Models

- **Ollama** models appear as soon as they are pulled: `ollama pull qwen3.5:9b`. Remove with `ollama rm <name>`.
- **MLX** models are listed in `forge.json` under `mlx_models` (Hugging Face repo ids). A model not on disk says so in Chat with a Download button (a job; progress on the Jobs page). Only one MLX model is held in memory at a time, and it is released after 5 idle minutes (`mlx_keep_alive_s`), as Ollama does.
- **Remote** models come from any server that speaks the OpenAI chat API (a self-hosted vLLM or llama.cpp server, a GPU box), listed in `forge.json` under `remote_servers`. They appear in Chat, Compare, the bench and to agents like the local ones, as `remote:<server>:<model>`.

On a 16 GB Mac, keep to models of about 9B parameters at 4-bit. A 9B model takes about 6-8 GB while loaded. Ollama unloads a model five minutes after its last use. The footer shows memory in use, swap and the models held; every job records its peak.

## Pages

| Page | What it is for |
|---|---|
| Chat | Talk to any local model. Pick a model, a system prompt (load a saved one, or Save as prompt to keep yours), thinking on or off. Conversations are saved; you can switch model mid-chat and each answer keeps its model and speed. |
| Compare | One prompt to several models in turn, answers side by side; Copy all gives a Markdown digest. Every prompt in Chat has Compare and Copy. |
| Bench | One coding task to several models in turn, answers side by side, tests run on each answer. |
| Tools | A form for each tool plug-in, built from its manifest. Results play or show in place. |
| Jobs | Every tool and bench run, with logs and files. |
| Research | One card per repo or dataset under consideration: licence, what it does, fit, effort. |
| Roadmap | What comes next. |
| Keys | Make and revoke agent keys. |
| Logs | Events (jobs, errors with full detail) and Calls (the audit log of every API and MCP call). |

## Settings

Copy `forge.example.json` to `forge.json` and change only what differs. Keys:

- `host`, `port`: bind address. Keep `127.0.0.1` on a laptop.
- `data_dir`: conversations, outputs, jobs, audit log, key hashes, your saved prompts.
- `ui_owner_on_localhost`: the local browser is the owner. Set `false` on any shared or remote install.
- `ollama_url`: where Ollama listens.
- `mlx_models`: MLX repos offered in the model list.
- `mlx_keep_alive_s`: seconds an idle MLX model stays loaded (default 300; 0 keeps it).
- `remote_servers`: OpenAI-style servers offered as models, by name: `{"gpu-box": {"url": "http://10.0.0.5:8000/v1", "keychain": "forge-remote-gpu-box"}}`. `url` is the API base; `keychain` (optional) names the Keychain service holding its bearer key (`security add-generic-password -a "$USER" -s forge-remote-gpu-box -w`); `models` (optional) pins the list, otherwise the server's `/models` answer is used. A server that does not answer lists nothing.
- `overnight_window`: when jobs queued as overnight may run, local time (default `"23:00-07:00"`; `null` = whenever nothing else waits). When the window closes, a morning summary (what ran, what failed, what still waits) goes to the event log and the Jobs page.
- `runtimes`: named Python interpreters for tools (`forge`, `audio`, ...).
- `tool_dirs`: folders scanned for tool plug-ins.

## Where things live

- `server/forge/`: the server (one module per concern: auth, keys, audit, jobs, backends, tools, bench, routes, MCP).
- `index.html`, `css/`, `js/`: the UI, no build step.
- `tools/<id>/`: tool plug-ins.
- `catalog/`: bench tasks, evaluation sets, corpus sources, saved prompts (all JSON, all in git).
- `docs/ROADMAP.md` and `docs/RESEARCH.md`: what has been built and what has been tried; open work is in GitHub issues.
- `data/`: everything ForgeHorde writes (not in git).
