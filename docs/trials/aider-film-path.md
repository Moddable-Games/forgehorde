# Aider on a real issue: film path points

2026-11-20. Aider 0.86.2 (Apache 2.0) on a real gap in ForgeHorde: `server/forge/films.py` accepted a clip's movement points at any time from 0 to 3600 s, so a point at or past the clip's end was stored and then silently ignored by the editor. Two local models through ForgeHorde's `/v1` endpoint, each on its own throwaway clone of the repository with the same test (`test_film_path.py`: inside is fine; 0, the end and past the end are refused).

## Kept local

Aider's first run downloaded a 5 MB public list of model names and prices (litellm's `model_prices_and_context_window.json`, from raw.githubusercontent.com) into `~/.aider/caches`. Nothing of ours was sent; it is a plain download. For the second run the sandbox (`sandbox-exec`) blocked every outgoing connection except to this machine, and `LITELLM_LOCAL_MODEL_COST_MAP=True` makes the library use the list it ships with. Aider ran normally, so **it works fully offline** with:

- `LITELLM_LOCAL_MODEL_COST_MAP=True`, `--no-analytics`, `--no-check-update`
- `OPENAI_API_BASE=http://127.0.0.1:8765/v1` and a ForgeHorde key with the chat scope (from the Keychain at launch)
- the sandbox: writes only in the clone, temporary folders and Aider's cache; the Keychain and `~/.ssh` unreadable; outgoing network to localhost only

Command (whole-file edits, test after every edit):

```
aider --model openai/ollama:<model> --edit-format whole --yes-always --no-gitignore \
  --test-cmd "python3 test_film_path.py" --auto-test server/forge/films.py \
  --message "In server/forge/films.py, _check accepts a clip's path points anywhere in 0..3600 s. Make it refuse a path point whose t is not strictly after 0 and strictly before that clip's length ..."
```

## Results

| Model | Result | Time |
|---|---|---|
| qwen2.5-coder:7b | Failed: three commits that deleted 223 lines of `films.py` and rewrote the test itself; stopped at Aider's limit of three test-fix rounds, tests never passing | about 5 minutes |
| qwen3.5:9b | Passed first time: one 4-line change, one commit, ALL TESTS PASSED (5.1k tokens sent, 3.5k received) | about 10 minutes |

qwen3.5:9b's change was right but replaced the existing number check, so a non-number time would have raised a TypeError (a server error) instead of a refusal. The fix kept in ForgeHorde is its range check added after the number check.

## What it shows

- For real edits in a 200-line file, the 7B coder model is not safe with whole-file edits: it rewrote what it was not asked to touch, and changed the test to suit itself. Pin test files read-only (`--read test_film_path.py`) in future runs.
- qwen3.5:9b is slow but careful enough for small, well-specified fixes with a test. Its output still needs a review: it passed the test and quietly dropped a check the test did not cover.
- Next: try `--edit-format diff` with qwen3.5:9b (sends less, may be faster) and the test given as read-only.
