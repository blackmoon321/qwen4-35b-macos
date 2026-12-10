# Current settings and where they apply (llama.cpp configuration)

**English** | [한국어](configuration.ko.md)

Settings for the Strata configuration are in [strata.md](strata.md). This document describes the llama.cpp configuration.

It records the defaults of the configuration that was running as of 2026-12-08 KST. The repository is a separate checkout; the existing server kept running from the existing LocalLLM folder.

## Model and reasoning

| Item | Value | Meaning |
|---|---|---|
| Model | Tyne-kor/Qwen4-35B-A3B-Heretic-GGUF | t78 Q4_K_M, two GGUF shards |
| Model weights | Q4_K_M | Separate from KV cache quantization |
| Korean LoRA | LPFchan Multilingual-Fix | Applied as a separate adapter at launch; the original weights are not overwritten |
| Engine | llama.cpp b12987, commit ef708d40d | Official macOS arm64 artifact |
| Parallel slots | 2 | Number of concurrent LLM requests; not the same as the number of users or ARTEX tasks |
| Context per slot | 65,536 tokens | Whole context: input, output and thinking |
| Total context | 131,072 tokens | `-c 131072 -np 2 --no-kv-unified` |
| Batching | continuous batching | Requests share GPU time |
| KV K/V | q8_0 / q8_0 | Set explicitly for both the main model and the MTP draft |
| Thinking | on, effort low | Reasoning is not turned off; the effort instruction is lowered |
| Request effort policy | Low cap when the default is low | medium/high/xhigh/max requests are changed to low |
| MTP | draft-mtp, max 2 | Uses the built-in MTP, with no separate model process |
| Flash Attention | on | Cache computation option |
| Microbatch | 256 | `-ub 256` |
| Prompt RAM cache | 2,048 MiB | `--cache-ram`; not the whole KV size and not a cap on model RAM |
| GPU offload | `-ngl all` | The per-layer token embedding is assigned to the CPU separately |
| Model loading | mmap, lazy on | Some tensor rows are read from the file when needed |
| Tensor exception | `per_layer_token_embd=CPU` | Configuration that uses SSD mmap |
| Sampling | temp 1.0 / top_p 0.95 / top_k 20 / min_p 0 / presence_penalty 0 | Defaults with thinking on; an individual request can override them |

The SSD is used for access to some weights and for OS file mapping and swap. It does not give RAM-like speed or an unlimited fix for memory shortage. A third LLM request waits for a free slot, and generation for other requests can slow down during prefill of a long input.

The KV cache was F16 at first. A Metal OutOfMemory during concurrent 3×64K F16 generation led to changing the KV of the main model and of MTP to Q8_0, which is still the setting. The model's Q4_K_M file itself was not changed.

## Config files and precedence

- `config/default.env`: shared defaults under version control.
- `config/local.env`: personal paths and settings. Ignored by Git. Environment variables take precedence.
- `scripts/common.sh`: reads the config files and checks for Python 3.14+. Local settings are filled in first, then defaults.
- `launch-model.sh`: computes context per slot × slots and turns the model/LoRA/MTP/Metal options into the actual engine arguments.
- `compat/run_stack.py`: manages the model and proxy processes, network binding and CORS, and decides the effort cap.
- `compat/proxy.py`: tool-schema repair, effort cap, HTTP/SSE forwarding.
- `compat/fact_schema.py`: record_fact fields and the constraint to real intent IDs.
- `logs/model.log`, `logs/compat-proxy.log`: logs when run from a new checkout. Not a source of settings.

`QWEN4_REASONING_EFFORT_CAP=auto` means a low cap when the server effort is low and no cap otherwise. Setting `none` removes the cap. Setting `off` forwards every request as a reasoning-off request, whatever effort it asks for. The cap function does not turn thinking on for a request with thinking off or `enable_thinking=false`. The engine may reject request settings that contradict each other.

The current model template supports `low/high/xhigh` and off. Sending `medium` straight to the engine returns HTTP 400. A proxy with the low cap on lowers medium to low before forwarding. Low is not a budget that fixes the number of thinking tokens, so it does not mean a request always finishes within a set time.

Optional paths: `QWEN4_MODELS_DIR`, `QWEN4_ENGINE`, `QWEN4_PYTHON`. Do not include shell quotes in the value of a raw environment variable or a personal setting. `QWEN4_DRY_RUN=1 ./launch-model.sh` shows the paths and arguments.

## Network and sessions

- Public entry point: `0.0.0.0:18082`, serving the web UI and the API together.
- Internal model: `127.0.0.1:18084`. Two ports do not mean two models.
- API: `/v1/chat/completions`, `/v1/responses`; model alias `qwen4-heretic-tyne-kor`.
- Status: `/health`, `/slots`, `/__compat/info`.
- No user authentication or per-user access control by default. Web conversations are stored in the browser's local storage per origin, and a slot is not a fixed per-user session.
- The current LAN IP depends on the environment, so it is not pinned in the repository. The list of local interfaces for CORS is built at start.

## The existing running installation and the repository

The `launch-model.sh` of the existing running installation holds the same defaults, and `compat/run_stack.py` applies the proxy's low cap. The existing log file is still named `server-32k-high.log`, but the actual current setting is 2×64K/low. A new checkout uses `model.log` to avoid the confusion.

Committing and pushing the repository does not change a running process. To switch to a new checkout, stop the existing stack with that stack's own stop command, then run the new `launch.sh`. Model files can be reused through a personal `QWEN4_MODELS_DIR`.
