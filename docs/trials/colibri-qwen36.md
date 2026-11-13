# colibri: Qwen3.6-35B-A3B on the 16 GB laptop

2026-11-13. colibri v2.1.0 (commit 0a5504a, Apache 2.0), CPU build (the Metal build stops on a missing C++ header in the Command Line Tools, and colibri's Metal path does not cover Qwen3.6 anyway). Model: unsloth/Qwen3.6-35B-A3B-GGUF, UD-Q4_K_M, 22.1 GB (Apache 2.0). Built, imported and run under sandbox-exec with no network beyond this machine.

## Download

About 1 MB/s from Hugging Face over most of a day, with the connection dropped three times (8.5, 20.0 and 21.3 GB). `curl -C -` picked up each time; the finished file matched the published size to the byte.

## Timed runs

The same prompt three times ("In two sentences, explain what a mixture-of-experts language model is."), `--ram 8`, 128 tokens allowed. Each answer was the same 75 tokens, clean and on topic.

| Run | Total | Peak memory |
|---|---|---|
| Cold | 47.8 s | 2.8 GB |
| Warm | 43.4 s | 2.8 GB |
| Warm again | 43.3 s | 2.8 GB |

No swap. Totals include the engine and its server starting (a few seconds), so generation is about 2 tokens a second. Through ForgeHorde's backend afterwards: 1.9 tok/s, 2.6 s to start the server.

## Verdict

Usable for testing, too slow for daily chat. A 35B model fits in under 3 GB because the experts stay on disk. Added as the `colibri` backend (model id `colibri:qwen36-q4km`) for chat, Compare and one full eval run; the engine and model live in `~/.local/share/forge/colibri` (outside the repo), and `coli serve` runs under `server/forge/backends/colibri.sb`.
