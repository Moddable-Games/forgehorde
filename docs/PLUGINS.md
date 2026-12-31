# Writing a tool

A tool is a folder in `tools/` with a manifest and a script. ForgeHorde finds it on the next request (no restart), builds its form in the UI, lists it over REST and MCP, and runs it on a job queue: `"heavy": true` (the default; a model of a few GB) waits for the heavy lane, one at a time, so two big models never share the 16 GB; `"heavy": false` (image checks, models under about 1 GB) runs in the light lane beside it.

## tool.json

```json
{
 "id": "kokoro-voices",
 "name": "Kokoro voices",
 "summary": "One line on what it does.",
 "category": "audio",
 "runtime": "audio",
 "entry": "run.py",
 "heavy": true,
 "inputs": {
  "text": {"type": "text", "label": "Line", "required": true, "multiline": true, "max_length": 2000},
  "voice": {"type": "choice", "label": "Voice", "default": "bf_emma", "choices_from": "voices.json"},
  "speed": {"type": "number", "label": "Speed", "default": 1.0, "min": 0.5, "max": 2.0, "step": 0.05}
 },
 "outputs": ["audio"],
 "model": "hexgrad/Kokoro-82M",
 "model_name": "Kokoro 82M",
 "licence": "Apache 2.0",
 "source": "https://huggingface.co/hexgrad/Kokoro-82M"
}
```

`model_name` is the short name the Gallery shows on each item. A tool that runs several models reports the one it used as `data.model` in its result instead.

`results` (optional) lists file patterns for a run's end results, such as `["*.mp4"]`. Only matching files become Gallery items; the run's other files (layers, maps, pages) are listed as parts in the first result's details. Leave it out and every file is an item.

- `runtime` names a Python interpreter from the `runtimes` setting. A tool runs in whatever environment already has its model installed; ForgeHorde itself never imports torch.
- Input types: `text`, `number`, `choice`, `image`, `audio`, `points`. Choices come inline (`"choices": [...]`) or from a JSON file in the tool folder (`choices_from`), as plain values or `{"value", "label"}`.
- `image`: the form shows a file picker that uploads at once; agents upload with `POST /api/uploads` (or MCP `upload_image`) and pass the returned id, or pass `job:<job id>/<file>` to use another job's output. `run.py` receives the file's path. PNG, JPEG, WebP and GIF up to 25 MB, checked by their bytes.
- `audio`: the same for sounds (WAV, MP3, FLAC, Ogg up to 120 MB; the form shows a player). The same upload route takes them (MCP `upload_image` too, despite its name).
- `points`: clicks on an image input (`"image": "<input name>"`), as `[[x, y, 1], [x, y, 0]]` in the image's pixels: 1 = keep, 0 = leave out (shift-click in the form). `min` and `max` bound the count.
- `help` on any input adds a line of guidance under it.
- `show_when` (`{"<choice input>": [values]}`) shows an input only while each named choice holds one of those values, as the Music tool shows lyrics for ACE-Step only and the source sound for its source modes; a hidden input is not sent, so the tool gets its default.
- `max_tokens` and `tokenizer` on a text input (`"max_tokens": 77, "tokenizer": "clip"`) count the text in the model's own tokens as it is typed (`POST /api/tokens`, `server/forge/token_count.py`) and show, greyed under the box, the words the model never reads. `max_tokens_when` (`{"<input>": [values]}`, a choice or ticked boxes) counts only while one of those values is picked, as Redraw counts only while an SDXL model (Animagine, Illustrious) is ticked. Declared on SDXL and Redraw. Anima has no such window (its text encoder reads long prompts in full), and FLUX.2 Klein and Z-Image read far more than a prompt needs, so they declare none. `clip` is the only tokenizer so far: exact, from the SDXL tokenizer files in the Hugging Face cache.
- `other` on a `multi` input (`{"type": "number"|"text", "min", "max", "placeholder"}`) adds a box for values of one's own beside the listed choices, comma-separated, each checked like a field of that type (the redraw strength takes any value from 0.05 to 1).
- `"checker": true` marks a tool whose files are check reports or repaired copies of existing art (the art check): the Gallery hides them unless Show check outputs is ticked.
- `"people": true` marks a tool that draws characters (Generate, Redraw, video): its form gets a Person box that fills the prompt, tags, Avoid list and a kept picture from the People page, and the run records the person (`person` in the run request). A run naming a person is refused when its inputs break that person's rules: gendered words for a neutral character, or a hidden face guarded neither in the prompt ("The face is always hidden") nor in an `avoid` or `negative` input.
- Inputs are checked against the manifest before a job is queued: unknown names, out-of-range numbers and values not in the choices are refused.
- `licence` and `source` show on the tool's page. Fill them in from the source, not from memory.
- Add each model the tool offers to `catalog/hosting.json`: may its outputs be used commercially, and may it be run as a hosted service for others? The tool's page shows the answer, and `tests/test_hosting.py` fails for a tool without one. A model served by a provider also falls under that provider's own terms, which can differ from the model's licence: [Cloudflare's developer platform terms](https://www.cloudflare.com/service-specific-terms-developer-platform/) for Workers AI, [fal's terms of service](https://fal.ai/legal/terms-of-service) for fal. Read both before offering anything.

## run.py

The script reads one JSON object on stdin and writes files into the job's folder:

```python
import json, sys

job = json.loads(sys.stdin.read())          # {"inputs": {...}, "outdir": "/.../data/outputs/<job id>"}
print("loading model", file=sys.stderr)     # stderr lines become the job's live log
# ... write files into job["outdir"] ...
print(json.dumps({"files": ["out.wav"], "text": "optional", "data": {"seconds": 3.2}}))   # last stdout line
```

It runs with `python -I` (isolated: no user site, no script folder on the path) and its working folder is the output folder. A non-zero exit fails the job with the last log lines. Files not in the output folder are dropped from the result.

The UI shows audio files as players, images inline, and other files as links. Pictures, sounds and videos also appear on the Gallery page, where Run again sends the job's inputs back to its tool. If `data` holds `images: [{"file", "seed", "seconds", "peak_gb"}]`, the gallery shows each file's own time and memory; `data.model` and `data.model_licence` name the model when one tool runs several.

## Checklist for a new tool

1. Folder and manifest, licence read from the source.
2. Run the script by hand once with a JSON line on stdin.
3. Open the Tools page, run it, check the output plays or shows.
4. Record it: the model or repository in docs/RESEARCH.md (licence, fit, verdict), the step in docs/ROADMAP.md, and close its GitHub issue.
