# MCP

Forge is an MCP server over streamable HTTP at `http://127.0.0.1:8765/mcp`. It uses the same keys, scopes and audit log as the REST API.

## Connect Claude Code

Make a key for the agent (Keys page, or `bin/forge-key new claude-code chat,run-tools,read-outputs`). Then add the server, reading the key from the Keychain as you add it:

```
claude mcp add --transport http forge http://127.0.0.1:8765/mcp \
  --header "Authorization: Bearer $(security find-generic-password -s forge-agent-claude-code -w)"
```

Claude Code keeps that header in its own config (`~/.claude.json`, or `.mcp.json` with `--scope project`, which must then stay out of git). Give it a key with only the scopes it needs, and revoke and remake the key if that file is ever shared.

Each agent gets its own key, so the audit log shows who did what and a key can be revoked alone. Forge must be running (`bin/forge`) for the tools to answer.

## Tools

| Tool | Scope | Does |
|---|---|---|
| `list_models` | chat | local models and their ids |
| `chat(model, message, system?, conversation_id?, temperature?, think?)` | chat | one message, the whole answer back; saves the conversation and returns its id |
| `list_tools` | run-tools | tool plug-ins with their inputs and allowed choices |
| `upload_image(data_base64)` | run-tools | an image for a tool's image input; returns `{id}` |
| `run_tool(tool_id, inputs_json)` | run-tools | queue a tool job; returns the job |
| `get_job(job_id)` | read-outputs | status, log, result |
| `read_output(job_id, name)` | read-outputs | text files as text; other files as a local path and REST URL |
| `list_conversations` | read-outputs | saved conversations |
| `bench_tasks` | read-outputs | coding tasks |
| `run_bench(task, models, run_tests?)` | run-tools | queue a bench run |

A call without the scope fails with the reason ("this key lacks the 'run-tools' scope"); a connection without a valid key is refused with 401 before MCP starts.

## Typical flow

1. `list_models`, then `chat` with `ollama:qwen3.5:9b` for a second opinion from a local model.
2. `list_tools`, then `run_tool("kokoro-voices", "{\"text\": \"...\", \"voice\": \"bf_lily\", \"treatment\": \"city\"}")`.
3. `get_job` every few seconds until `done`; `read_output` for the file.

An image tool: `upload_image` (or pass `job:<job id>/<file>` from an earlier job), then `run_tool("sam-cutout", "{\"image\": \"<id>\", \"points\": [[200, 345, 1]]}")`.

Heavy jobs run one at a time, so a job may wait in the queue behind another.
