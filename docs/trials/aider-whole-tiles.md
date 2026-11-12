# Aider on a local model: whole_tiles

2026-11-12. Aider 0.86.2 (Apache 2.0) driving **qwen3.5:9b** through ForgeHorde's OpenAI-compatible endpoint (`/v1`), on a throwaway git repository in a sandbox (writes limited to the trial folder; the Keychain, ~/.ssh and private folders unreadable; analytics and update checks off).

## The task

`tiles.py` held `whole_tiles(width, height, tile=48)` with two bugs: the canvas rounded down instead of up, and the art was neither centred left to right nor set on the bottom edge. `test_tiles.py` had three tests, all failing.

Command (key read from the Keychain at launch, never written down):

```
aider --model openai/ollama:qwen3.5:9b --edit-format whole \
  --test-cmd "python3 test_tiles.py" --auto-test --yes-always tiles.py \
  --message "Fix whole_tiles in tiles.py so test_tiles.py passes. ..."
```

with `OPENAI_API_BASE=http://127.0.0.1:8765/v1` and `OPENAI_API_KEY` set to a ForgeHorde key with the chat scope.

## What happened

1. First edit: rounded the canvas up and set the art on the bottom edge, but left `offset_x = canvas_width - width` (not centred). Committed as `1b86aa3`.
2. Aider ran the tests on its own: one failure (`whole_tiles(100, 50)` gave offset 44, expected 22). It fed the failure back to the model.
3. Second edit: `offset_x = (canvas_width - width) // 2`. Committed as `b08a930`. Tests: **ALL TESTS PASSED**.

About 9 minutes in all; 2.1k tokens sent and 1.4k received on the final exchange. Aider printed "summarization failed" twice while closing (its chat summary step at exit), which did not affect the result.

## The final change

```diff
@@ -8,8 +8,13 @@ def whole_tiles(width, height, tile=48):
     art is centred left to right and sits on the canvas's bottom edge (its
     feet on the tile line).
     """
-    canvas_width = (width // tile) * tile
-    canvas_height = (height // tile) * tile
-    offset_x = canvas_width - width
-    offset_y = 0
+    # Round up to nearest multiple of tile
+    canvas_width = ((width + tile - 1) // tile) * tile
+    canvas_height = ((height + tile - 1) // tile) * tile
+    
+    # Center left-to-right (odd padding goes right, so offset_x rounds down)
+    offset_x = (canvas_width - width) // 2
+    # Sit on bottom edge (offset_y is full vertical padding)
+    offset_y = canvas_height - height
+    
     return canvas_width, canvas_height, offset_x, offset_y
```

## What it shows

- The `/v1` endpoint is enough for a real coding agent: no ForgeHorde changes were needed for Aider.
- The test-and-retry loop matters more than the first answer: the model's first edit was half right, and the failing test steered the second.
- Next: a real small issue on a throwaway branch of one of our repositories, and qwen2.5-coder:7b (faster) against qwen3.5:9b on the same task.
