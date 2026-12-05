# MCP

ForgeHorde is an MCP server over streamable HTTP at `http://127.0.0.1:8765/mcp`. It uses the same keys, scopes and audit log as the REST API.

## Connect an agent

Any MCP client that speaks streamable HTTP can connect: it needs the URL above and an `Authorization: Bearer <key>` header. Agents without MCP use the same key on the REST API (`docs/API.md`).

1. Make a key for the agent, named after it. `--quiet` saves the key to the Keychain without printing it:

   ```
   bin/forge-key new <agent> chat,run-tools,read-outputs --quiet
   ```

2. Give the client the header without writing the key into its config. `bin/forge-mcp-headers <agent>` prints `{"Authorization": "Bearer ..."}` from the Keychain item `forge-agent-<agent>`:
   - **Clients that run a command for headers** call `bin/forge-mcp-headers <agent>` each time they connect.
   - **Clients that read headers from an environment variable** get the key at launch: `FORGE_KEY="$(security find-generic-password -s forge-agent-<agent> -w)" <client>`, with the client set to send `Authorization: Bearer $FORGE_KEY`.
   - **Clients that only take a fixed header in a config file** would store the key in that file: prefer a narrow key (`chat` only) and revoke it when done.

3. Start ForgeHorde (`bin/forge`); the tools answer only while it runs.

Each agent gets its own key, so the audit log shows who did what and a key can be revoked alone (`bin/forge-key revoke <agent>`).

### Example: Claude Code

Claude Code runs a header command (`headersHelper`):

```
bin/forge-key new claude-code chat,run-tools,read-outputs --quiet
claude mcp add-json forge '{"type": "http", "url": "http://127.0.0.1:8765/mcp",
  "headersHelper": "/path/to/forge/bin/forge-mcp-headers claude-code"}' -s local
```

`-s local` keeps the server to the project you run it in; `-s user` makes it available everywhere. `claude mcp get forge` shows whether it is connected.

## Tools

| Tool | Scope | Does |
|---|---|---|
| `list_skills` / `read_skill(uri)` | any key | ForgeHorde's skills and their files, for clients without the Skills extension |
| `search(code)` | read-outputs | Code Mode: JavaScript run against the catalogue (tools, functions, skills); returns only what the script returns |
| `execute(code, collection?, label?, wait_s?)` | run-tools | Code Mode: one script that chains tools; runs as a job in the script lane |
| `list_models` | chat | local models and their ids |
| `chat(model, message, system?, conversation_id?, temperature?, think?)` | chat | one message, the whole answer back; saves the conversation and returns its id |
| `list_tools` | run-tools | tool plug-ins with their inputs and allowed choices |
| `upload_image(data_base64)` | run-tools | an image for a tool's image input; returns `{id}` |
| `run_tool(tool_id, inputs_json, collection?, label?)` | run-tools | queue a tool job; returns the job. `collection` and `label` group it on the Gallery page |
| `get_job(job_id)` | read-outputs | status, log, result |
| `read_output(job_id, name)` | read-outputs | text files as text; other files as a local path and REST URL |
| `list_conversations` | read-outputs | saved conversations |
| `bench_tasks` | read-outputs | coding tasks |
| `run_bench(task, models, run_tests?)` | run-tools | queue a bench run |
| `list_documents(kind)` | read-outputs | Studio documents: `sprite`, `song`, `film` or `design`, newest first |
| `get_document(kind, doc_id)` | read-outputs | one sprite, song, film or design (schemas in API.md) |
| `save_document(kind, document_json, base_rev?)` | run-tools | create or replace one; a stale `base_rev` is refused so a person's edits in the open editor are never lost; the open editor follows the save; a design's changed effect layers are baked before it returns (as the editor's Save) |
| `render_document(kind, doc_id)` | run-tools | a sprite, song or film rendered as its editor's Gallery button does (headless browser, the editor's own code): GIF or PNG, WAV and MP3, WebM and MP4 (a film is drawn frame by frame, then checked: `checks`; caption tracks also as SRT and VTT). Returns `{job, files, checks}` |
| `film_frames(film_id, times?, count?)` | run-tools | look at a film without rendering it: frames at `times` (seconds) or `count` spread over it (default 12), as PNGs plus a contact sheet with each frame's time, in the Gallery. Returns `{job, files}` |
| `import_lmms(path, name?)` | run-tools | an LMMS project on this machine as a new song: notes, beat and bassline (unrolled), effects, volume and pan automation; instruments the browser cannot play sampled by LMMS. Returns `{id, rev, warnings, missing}` |
| `export_lmms(song_id, place, folder?, name?, replace?)` | admin | a song saved as an LMMS project into a save place; one that came from LMMS is written over its original, so what only LMMS has stays |
| `render_lmms(song_id)` | run-tools | LMMS renders the song into the Gallery beside the editor's mix; returns a task |
| `lmms_task(task_id)` | read-outputs | an LMMS render or stems task: status, message, result |
| `design_presets` | read-outputs | page sizes for new designs, export formats and the fonts on this machine (PostScript names) |
| `export_design(design_id, format?, page?, scale?, dpi?, all_pages?)` | run-tools | a design exported into the Gallery (collection Designs): png, jpeg, webp, pdf, print (PDF/X-4 CMYK with bleed and crop marks), svg or psd. Returns `{job, files, notes}` |
| `check_design(design_id)` | read-outputs | what may go wrong in print or online: low-resolution or stretched pictures, missing or restricted fonts, effects drawn as pictures |
| `import_psd(path, name?)` | run-tools | a Photoshop file on this machine as a new design (layers, groups, blends; text editable when its font is installed). Returns `{id, rev, warnings}` |
| `design_from_layers(job_id)` | run-tools | a finished `design-layers` job (run_tool on a picture) as a new design with editable text, subject and background layers. Returns `{id, rev, notes}` |
| `trace_design_layer(design_id, layer, page?, detail?)` | run-tools | a picture layer (name or index) traced into a vector layer just above it; the picture is hidden. Returns `{id, rev, shapes}` |
| `list_design_templates()` | read-outputs | starter templates and designs saved as templates |
| `design_from_template(template, brand?, name?)` | run-tools | a new design from a template, in a brand kit's fonts, colours and logo. Returns `{id, rev, notes}` |
| `list_brand_kits()` / `save_brand_kit(kit)` | read-outputs / run-tools | brand kits: five role colours, extra colours, heading and body fonts, logos |
| `apply_brand_kit(design_id, brand)` | run-tools | a saved design restyled by a kit and saved. Returns `{id, rev, notes}` |

A call without the scope fails with the reason ("this key lacks the 'run-tools' scope"); a connection without a valid key is refused with 401 before MCP starts.

## Typical flow

1. `list_models`, then `chat` with `ollama:qwen3.5:9b` for a second opinion from a local model.
2. `list_tools`, then `run_tool("kokoro-voices", "{\"text\": \"...\", \"voice\": \"bf_lily\", \"treatment\": \"city\"}")`.
3. `get_job` every few seconds until `done`; `read_output` for the file.

An image tool: `upload_image` (or pass `job:<job id>/<file>` from an earlier job), then `run_tool("sam-cutout", "{\"image\": \"<id>\", \"points\": [[200, 345, 1]]}")`.

Heavy jobs run one at a time, so a job may wait in the queue behind another.

## Skills, Tasks and Code Mode

ForgeHorde speaks MCP protocol 2026-07-28 and two of its extensions, and adds Code Mode on top. Clients that do not know an extension get the plain behaviour, so nothing here breaks an older client.

### Skills (`io.modelcontextprotocol/skills`)

The server serves its own guidance next to its tools: each folder in `skills/` is a skill (a `SKILL.md` with `name` and `description` frontmatter, plus supporting files). Clients with the extension call `skills/list` and `skills/get` and read files at `skill://<name>/<path>` with `resources/read`; each manifest carries every file's size and SHA-256 digest. Clients without it use `list_skills` and `read_skill`.

| Skill | For |
|---|---|
| `forgehorde-jobs` | running tools as jobs: inputs, collections and labels, waiting, sharing the queue, approvals |
| `publishing-licences` | which models suit public or commercial work; its table is built from every tool's own licence record when the server starts |
| `covered-facesets` | facesets for masked, helmeted or hidden faces, and checking no face shows |

Add a skill by adding a folder. Quote a description that contains a colon: a skill whose frontmatter does not parse is left out (and logged), never fatal.

### Tasks (`io.modelcontextprotocol/tasks`)

A ForgeHorde job is a durable task. When a request declares the tasks extension in its capabilities, `run_tool`, `run_bench` and `execute` return a task handle (`resultType: "task"`, `taskId` = the job id) instead of the job. `tasks/get` reports `working` (with the place in line, or the latest log line, as `statusMessage`), then `completed` with the result a blocking call would have given (a failed job is `completed` with `isError`, as a failed tool call is) or `cancelled`. `tasks/cancel` cancels the job; `tasks/update` is accepted, though no ForgeHorde job asks for input yet. Poll intervals: 30 s for heavy jobs, 15 s for scripts, 5 s for light jobs.

### Code Mode (`search`, `execute`)

After Cloudflare's Code Mode and Anthropic's "code execution with MCP": instead of one tool call per step, with every picture name and log passing through the model, an agent writes one script. Intermediate results stay on this machine; only the script's return value and its `console.log` lines go back.

`search(code)` runs against `catalog` (`{tools, functions, skills}`) and returns what the script returns:

```js
return catalog.tools.filter(t => t.category === "image" && !t.licence.includes("non-commercial")).map(t => t.id)
```

`execute(code)` gives the script a `forge` client:

```js
const sheet = "job:20261201-130602-a4b03b/flux2-klein-4b-12.png";
const face = await forge.run("faceset", {character: sheet, face: "hidden", covered: "both", model: "flux2-klein-4b"},
                             {collection: "Cast", label: "Guard faceset"});
const cut = await forge.run("birefnet-cutout", {image: forge.file(face.job, "01-neutral.png")});
await forge.call("add_to_cast", {character_id: "guard",
  media_json: JSON.stringify([{src: forge.file(cut.job, "cutout.png"), type: "image", kind: "reference", note: "neutral, cut out"}])});
return {checks: face.result.data, cutout: cut.job};
```

| `forge.` | Does |
|---|---|
| `tools()` | every tool with its inputs |
| `run(tool, inputs, {collection, label, priority, person})` | start a job and wait: `{job, status, result, error}` |
| `start(...)` / `wait(job)` | start several, then wait for each |
| `file(job, name)` | `job:<id>/<name>`, to pass a result to the next tool |
| `output(job, name)` | a text file's text, or `{path, url}` for media |
| `call(name, args)` | any other MCP tool (not `search` or `execute`) |

How it is kept safe:

- The script runs in QuickJS compiled to WebAssembly (`tools/code-mode/run.mjs`, quickjs-emscripten, MIT), in a Node process started with Node's permission model, read access to its own folder only and an empty environment. There is no `fetch`, network, file, process or timer inside the script.
- Its only way out is a request to ForgeHorde, answered as the agent who sent the script: that key's scopes, and one audit line per call. The sandbox never holds a key.
- 64 MB of memory, 10 s of CPU for each stretch of script code (waiting on a job costs nothing), 60,000 characters of return value, 200 log lines.
- `execute` runs as a job in the script lane (one script at a time; the Jobs page shows it), so a script that waits an hour on a faceset survives the agent disconnecting and can be collected as a task. If it finishes within `wait_s` (up to 60 s) the result comes straight back.
- A script is never run twice: if ForgeHorde restarts while one runs, it fails rather than queue its jobs again. Cancelling a script also cancels its jobs that have not started.

Install the sandbox once: `npm install` in `tools/code-mode`.

