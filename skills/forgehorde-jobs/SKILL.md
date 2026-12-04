---
name: forgehorde-jobs
description: "How to run ForgeHorde's tools as jobs and collect their results: pick a tool, pass a picture, group results, wait for the job and read its files without flooding the conversation. Use before the first run_tool call in a session."
---

# Running ForgeHorde jobs

ForgeHorde runs open models on one laptop. Every tool run is a job in a queue, and heavy jobs (pictures, video, most audio) run one at a time.

## The flow

1. `list_tools` once. Each tool lists its inputs, the allowed choices and whether it is heavy. Pass only inputs the tool names.
2. A tool that takes a picture: `upload_image` first, or pass `job:<job id>/<file name>` to use a file an earlier job made. Chaining by `job:` costs nothing: the file never leaves the machine.
3. `run_tool(tool_id, inputs_json, collection, label)`. Always give a `collection` (the project, such as "Site art 2026-12-01") and a `label` that says what this one picture or clip is for. The person reviews results by collection on the Gallery page.
4. Wait. Pictures take 1 to 3 minutes each, video 10 to 20 minutes, a faceset 15 to 60 minutes. Do not poll faster than every 30 seconds for heavy jobs; `queue` shows what runs and what waits.
5. `get_job` for status and the result's file list; `read_output(job, name)` for one file. Text comes back as text; pictures come back as a local path and a URL, so look only at the ones you need.

## Being a good neighbour in the queue

- The person may have paused the heavy lane or put their own work first. Never unpause it unless they asked.
- `steer_job` moves your own waiting job (`move: "top"`) only when the person asked for it to go first.
- `cancel_jobs` by `collection` clears a batch you queued by mistake; it never touches other people's jobs.
- Two takes (`count: 2`, or two seeds) are usually enough to pick from. Ten takes of everything fills the queue for hours.

## Results need approval

Pictures, voices and clips for a character go to the Cast as waiting media (`add_to_cast`), and the person approves or rejects them. Never mark your own result approved.

## When something fails

`get_job` shows the log. A failure in the first seconds is usually a wrong input name or choice: read the tool's inputs again. A failure after minutes is usually memory: say so and let the person decide; do not requeue the same heavy job in a loop.
