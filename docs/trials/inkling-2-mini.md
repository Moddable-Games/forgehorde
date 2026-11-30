# Inkling 2 Mini as the comic planner (2026-11-25)

Could Thinking Machines' Inkling 2 Mini (Apache 2.0; 26.4B mixture of experts, 3.4B active, layers 6 to 17 looped three times; reads images) plan comic panels in place of qwen3.5:9b? The test: Neon Knights Issue 1 through `tools/comics/plan-issue.py`'s own prompt and checks (rpgjs), the same panels for both models.

## Setup

- Unsloth's GGUF in `~/ai/Inkling-2-Mini-GGUF`: UD-Q2_K_XL (9.14 GB, 91.6 % top-token agreement with the full model per Unsloth), mmproj-F16 (0.64 GB), the dspark drafter (Q8_0, 0.50 GB).
- Homebrew's llama.cpp (1.0.0, 13 November) does not know the architecture, so mainline llama.cpp was built in `~/ai/llama.cpp-src` (commit 36d818e, Metal). The Command Line Tools' C++ headers needed `-DCMAKE_CXX_FLAGS="-nostdinc++ -isystem /Library/Developer/CommandLineTools/SDKs/MacOSX.sdk/usr/include/c++/v1"`, as for stable-diffusion.cpp.
- llama-server with Unsloth's settings (temperature 1.0, top-p 1.0, top-k 0, min-p 0, `--spec-type draft-dspark --spec-draft-n-max 2`), `--ctx-size 8192 --parallel 1` (the default four slots multiply the cache), the heavy lane paused and Ollama stopped first.

## Result: out of GPU memory, twice

1. First run (morning): Metal out of memory (`kIOGPUCommandBufferCallbackErrorOutOfMemory`). Cause found: an Ollama runner stuck in "Stopping..." still held 9 GB.
2. Second run (13:10), with that runner killed, one slot and an 8192 context: every request failed with HTTP 500 in 8 to 11 s. The log shows the drafter's batch failing first (`llama_process(ctx_dft) failed`, `failed to process speculative batch`), then Metal out of memory again. System memory free fell to 8 % while loaded.

Stopped there (two failed attempts). Untried next steps, one at a time: no drafter (saves its 0.5 GB of weights and its own cache), then a 4096 context, then a smaller quant if Unsloth publishes one. The 9.1 GB of weights alone sit close to what Metal gives the GPU on this Mac.

qwen3.5:9b then planned the whole issue (31 panels, about 110 s a panel with reasoning) and its version is drawn for review.
