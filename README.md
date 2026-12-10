# Qwen4 35B on macOS, as a local model for Codex and ARTEX

**English** | [한국어](README.ko.md)

Run a local LLM on an Apple Silicon Mac and use it as the model behind **Codex CLI** and **ARTEX**, with no cloud API. The model is **Qwen4 35B (Tyne-kor Heretic Q4_K_M) + a Korean-fix LoRA + MTP**; it also answers in a web chat page and to any OpenAI-compatible client.

Agent tools such as Codex and ARTEX are written for cloud models, and a local model server does not accept their requests as they are: tool definitions arrive in shapes the model gets wrong, or in fields the server does not read. This repository installs the model **and the two small bridges that close those gaps**, so both tools can call their tools, edit files and run long tasks on the local model.

Clone the repository, run one install script, and it downloads the engine and the model, verifies them, and leaves everything ready to launch. The same model runs on **either of two engines**; both are in this repository.

```bash
git clone https://github.com/blackmoon321/qwen4-35b-macos.git
cd qwen4-35b-macos

# A. run with llama.cpp
./scripts/install.sh && ./launch.sh

# B. run with Strata
./strata/install.sh && ./strata/launch.sh
```

## Let an AI agent do it

You do not have to run the commands yourself. Give one of the sentences below to a coding agent (Codex, Claude Code, opencode, Cursor and the like) and it does the rest: the repository carries an [AGENTS.md](AGENTS.md) that tells the agent what to check, which commands to run, how to wait for the 35 GB download and the model load, and what to ask you first.

Install and start, with Strata:

```text
Clone https://github.com/blackmoon321/qwen4-35b-macos, then install and start it with Strata, following its AGENTS.md.
```

Install and start, with llama.cpp:

```text
Clone https://github.com/blackmoon321/qwen4-35b-macos, then install and start it with llama.cpp, following its AGENTS.md.
```

Use the local model from Codex:

```text
In the qwen4-35b-macos folder, install the Codex profile for the local model, following AGENTS.md.
```

Check the state:

```text
In the qwen4-35b-macos folder, tell me the install state and whether the server is running. Change nothing.
```

Start the server and get the connection values:

```text
In the qwen4-35b-macos folder, start the Strata server and give me the Codex and ARTEX connection values.
```

- The first install has to be done by an agent that runs on some other model, since the local one is not there yet. Do not have an agent that runs on the local model stop or restart the server it is talking to.
- The agent asks before it starts the download and before it writes the Codex profile to `~/.codex/`. Everything else stays inside the repository folder.
- Codex and opencode read `AGENTS.md` by themselves. For an agent that does not, keep the words "following AGENTS.md" in the request.

## How it works

```text
                      ┌─────────────── what this repository installs and runs ───────────────┐
 Web browser ───────▶ │ ─────────────────────────────────────────────┐                       │
                      │                                              ▼                       │
 ARTEX ─────────────▶ │  ARTEX bridge (compat/proxy.py)        ─▶  model server  ─▶  GPU     │
                      │  · repairs ARTEX tool schemas              (llama.cpp or             │
                      │  · caps reasoning effort                    Strata, Metal)           │
                      │                                              ▲                       │
 Codex CLI ─────────▶ │  Codex bridge (strata/codex/tool_proxy.py) ──┘                       │
                      │  · declares the tools Codex found by tool search    (Strata only)    │
                      └──────────────────────────────────────────────────────────────────────┘
```

Everything is one model in memory. The bridges are small local HTTP relays (Python standard library, about 3 MB of memory each): they adjust the request, forward it to the model server, and stream the answer back unchanged. With llama.cpp the web page is served through the ARTEX bridge port as well.

- **The model runs only on your Mac.** The model server listens on `127.0.0.1` and calls no external API.
- **Model files are not in the repository.** The installer fetches them from Hugging Face and GitHub Releases. The revision, size and SHA-256 of every file are pinned in `manifests/`, and a file that fails verification is not used.
- **Nothing else on the Mac is touched.** The installer writes only inside this repository folder (and a models folder if you name one). It installs no global Python packages and writes nothing to `~/.local`.
- **ARTEX and Codex are not modified.** The ARTEX bridge repairs the tool definitions a local model tends to get wrong and sets reasoning effort to `low`. The Codex bridge adds the tools Codex discovered with tool search to the request's tool list. Messages, tool arguments and responses are passed through unchanged, and `~/.codex/config.toml` is never edited.
- **The install resumes.** An interrupted download continues from where it stopped, and finished steps are skipped. If it stops, run the same command again.

## Choosing an engine

| | A. llama.cpp | B. Strata |
|---|---|---|
| Use it when | Many other apps stay open, or you restart often | Several long conversations alternate, as in ARTEX |
| Strengths | Starts in 10 s, light on swap, up to 3 slots | Conversation cache (RAM + SSD): long prompts are not re-read |
| Weaknesses | Alternating conversations often re-read the prompt | Starts in about 1 min, tighter on memory, 27 GB more disk |
| Disk | 35 GB model | 35 GB model + 27 GB prepared files |
| Web UI | <http://127.0.0.1:18082/> | <http://127.0.0.1:18086/> |
| Base URL for ARTEX | `http://127.0.0.1:18082/v1` | `http://127.0.0.1:18091/v1` |
| Codex CLI | Not set up | `codex -p strata` (bridge on `http://127.0.0.1:18090/v1`) |
| Model name | `qwen4-heretic-tyne-kor` | `qwen4-35b-a3b-tyne-kor-multilingual` |
| Korean LoRA | Applied as an adapter at launch | Merged into the output head at install |
| Defaults | 2 slots × 64K context, MTP, reasoning low | 2 slots × 64K context, MTP, reasoning low |

- Single-request generation speed is about the same on both (roughly 45–60 tokens/s, measured on an M3-series Mac with 36 GB RAM; it varies with the chip tier).
- **The two cannot run at the same time.** Two copies of the model do not fit in 36 GB of RAM, so each launch script refuses to start while the other engine is serving. Installing both and switching between them is fine: they share the model files.
- Numbers and measurement conditions are in [docs/benchmarks.md](docs/benchmarks.md). The two final configurations have not yet been compared on the same ARTEX task.

## Benchmarks

Four benchmarks behind the defaults. The tables, the conditions and the measurements not shown here are in [docs/benchmarks.md](docs/benchmarks.md). Each was run a few times on one machine, so read them as the size of an effect, not as exact figures; a caveat is printed on every chart.

**The two engines.** Generation speed is about the same, and Strata reaches the first token of a long prompt sooner. The third panel is not speed while answering: it is how long the server takes to start, once per launch. llama.cpp maps the model file and loads it as it is needed, so it is ready in about 10 s. Strata reads its experts into memory before it accepts requests (47–53 s of the 67 s in the engine log of six starts), which is what later lets it answer without touching the disk.

<img src="docs/img/bench-engines.svg" width="560" alt="Bar chart. Generation speed on a short input: llama.cpp 47.3, Strata 46.1 tokens per second. Time to the first token of a 10,926-token prompt: llama.cpp 17.5 s, Strata 13.9 s. Start until ready: llama.cpp 10 s, Strata 67 s.">

**Reasoning effort.** `low` passed as many checks as `high` in about half the time. With reasoning off the answers came fastest and were wrong far more often.

<img src="docs/img/bench-reasoning-effort.svg" width="560" alt="Bar chart. Code-analysis checks passed of 88: low 87, high 85, off 65. Mean time per task: low 19.2 s, high 33.9 s, off 7.5 s.">

**MTP drafting.** Turning MTP on raised generation speed on all three prompts, most on code.

<img src="docs/img/bench-mtp.svg" width="560" alt="Bar chart. Generation speed in tokens per second with MTP off and on: Korean explanation 41.2 and 47.3, Python code 44.7 and 59.6, English explanation 44.7 and 49.9.">

**Strata's conversation cache and slots under real ARTEX use.** After the tuning that became this repository's defaults, most prompt tokens were reused from the cache and prompt processing took about 40% less time.

<img src="docs/img/bench-artex-tuning.svg" width="560" alt="Bar chart. Before and after tuning under real ARTEX use: prompt tokens reused 37.8% and 80.9%; long prompts re-read by more than half, of 176: 117 and 21; total prompt-processing time 2,948 s and 1,773 s.">

The charts are drawn from [bench/charts.json](bench/charts.json) by `python3 bench/make_charts.py`.

## Conversation cache, KV cache and compaction

This is the part of the Strata configuration that matters most for agents, and the reason for the fourth chart above.

A model has to read the whole prompt before it writes anything, and reading is the slow part: roughly a minute for 20K tokens on this setup. What reading produces is the **KV cache**. While it is kept, the part of a conversation that was already read does not have to be read again.

| Name | What it is | Where it lives |
|---|---|---|
| KV cache | The computed state of the prompt read so far, for the conversation a slot is working on | In each slot: 2 slots, about 0.85 GB each at 64K context, stored as 8-bit values (`--kv int8`) to fit in memory |
| Conversation cache | The KV caches of conversations that are waiting, set aside so another conversation can use the slot | RAM first (about 2 GiB for up to 4 conversations, sized by the engine from free memory), then the SSD (`strata-home/data/conversation-spill/`, emptied at restart) |

When a turn ends the engine parks that conversation's KV cache; when its next request arrives the cache is restored into a slot and only the new part of the prompt is read. A line of the engine log shows it: `prompt 25472 tokens = 24789 reused + 683 read`.

**The one value this repository changes** is `conversation_cache_min_free_mib` in [strata/settings.json](strata/settings.json): 512 instead of the engine's 2560. It is the RAM that must stay free for a conversation to be parked. With this model loaded on a 36 GB Mac about 2 GiB is free, so at 2560 nothing was ever parked, and two alternating conversations each re-read their prompt from the start on every turn. At 512, prompt reuse under real ARTEX use went from 38% to 81%. To change it, put the key in `config/strata.local.json`, run `./strata/install.sh --step config` and restart.

**Compaction works against the cache.** A KV cache can be reused only for the part of the prompt that is identical from its first token. When a client compacts, it replaces the conversation so far with a summary; the prompt now differs near its beginning, and the next request is read again from that point on.

- **Between compactions** each turn reads only what was added, usually a few hundred tokens.
- **At a compaction** you pay for writing the summary and then for one re-read of the shortened prompt. In the engine log, requests that followed a 46K–47K prompt with a 19K–21K one reused nothing and took 54–57 s to read. They were picked out by the drop in prompt size; the log does not name compactions.
- **Where the threshold is.** With the profile from this repository Codex compacts at 49,152 tokens (`model_auto_compact_token_limit`, 75% of the 64K context). ARTEX compacts by its own profile setting.
- **The trade-off.** A lower threshold means more compactions and more re-reads; a higher one means fewer, with prompts closer to the 64K limit.
- **The same thing happens** when a new session starts, and when Codex's tool search changes the tool list, which sits at the front of the prompt.

The llama.cpp configuration also stores KV as 8-bit values (`QWEN4_KV_TYPE=q8_0`) and keeps a prompt cache in RAM (`QWEN4_CACHE_RAM`); it has no SSD tier.

## Requirements

| Item | Requirement |
|---|---|
| Mac | **Minimum: Apple M3 or later, 36 GB RAM or more** |
| Tools | Git, Python **3.14 or later** (check with `python3 --version`) |
| Disk | About 36 GB for llama.cpp; about 70 GB free recommended for Strata |
| Network | Needed only during install (Hugging Face, GitHub) |

If Python is older than 3.14 the install script says so and stops. To use a Python at another path, prefix the command with `QWEN4_PYTHON=/absolute/path/to/python3`. The installed Python is never upgraded.

## A. Install with llama.cpp

```bash
./scripts/install.sh
```

1. Downloads the official llama.cpp `b12987` macOS binaries into `bin/`.
2. Downloads the two model GGUF shards (23.7 GB, 11.5 GB) and the Korean LoRA (18 MB) into `models/`.
3. Verifies the size and SHA-256 of every file.

```bash
./launch.sh
```

When the model is loaded a `LocalLLM listen: ...` line appears. Open <http://127.0.0.1:18082/> in a browser. Stop with Ctrl+C in that terminal, or `./stop.sh` from another one. In Finder you can double-click `launch.command`.

> **Network exposure.** This proxy binds to `0.0.0.0:18082` by default, so other devices on the same network can reach it, and there is no login or API key check. To keep it to this Mac, launch with `QWEN4_HOST=127.0.0.1 ./launch.sh`.

## B. Install with Strata

```bash
./strata/install.sh
```

It runs nine steps in order and prints `[ok]` or `[run]` for each. Apart from the model download it takes a few minutes.

| Step | What it does |
|---|---|
| `models` | Downloads the two model GGUF shards and the LoRA (skipped if A already fetched them) |
| `llama-tools` | Downloads the llama.cpp tools used to merge the LoRA |
| `terminal` | Installs the newest Strata release into `strata-home/` with Strata's official install script |
| `prepare` | Strata fetches its Metal engine and prepares the model in the engine's format (about 27 GB) |
| `merge` | Merges the Korean LoRA into the model's output head |
| `pack` | Builds the Strata pack from the merged model |
| `mtp` | Downloads the MTP draft layer (375 MB) that Strata release uses and converts it |
| `config` | Writes the serving config from `strata/settings.json` |
| `cleanup` | Removes the two intermediate items only the merge needed |

```bash
./strata/launch.sh
```

The install takes **the newest Strata release** and records it in `strata-home/release.json`; running the installer again keeps that release. `./strata/install.sh --pinned` installs the last validated versions instead (Strata v0.2.28), which is the fallback if a newer release does not work with this setup.

Loading the model takes about a minute; it is ready when the web UI address and the ARTEX base URL are printed. Open <http://127.0.0.1:18086/>. Stop with Ctrl+C or `./strata/stop.sh`. This configuration listens on `127.0.0.1` only.

The LoRA is merged because Strata's Metal engine has no option to load a LoRA adapter at runtime. The original model file is not modified: only one tensor (the output head) of a copy is replaced. Step-by-step details are in [docs/strata.md](docs/strata.md).

## Check the install

```bash
./strata/install.sh --check
```

Changes nothing and only reports the state of each step (Strata configuration). Once the server is running, check that it answers. For the llama.cpp configuration use port `18082` and model name `qwen4-heretic-tyne-kor`.

```bash
curl -s http://127.0.0.1:18086/health
```

```bash
curl -s http://127.0.0.1:18086/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"qwen4-35b-a3b-tyne-kor-multilingual","messages":[{"role":"user","content":"Introduce yourself in one sentence."}],"max_tokens":200}'
```

## Connect your tools

Start the model first (`./launch.sh` or `./strata/launch.sh`). No login or API key is checked, so a client that insists on a key can be given any placeholder. The Strata addresses are reachable from this Mac only; the llama.cpp port listens on all interfaces by default (see the note under A).

| Client | llama.cpp | Strata | API |
|---|---|---|---|
| Web chat page | <http://127.0.0.1:18082/> | <http://127.0.0.1:18086/> | — |
| ARTEX | `http://127.0.0.1:18082/v1` | `http://127.0.0.1:18091/v1` | OpenAI Responses (`/v1/responses`) |
| Codex CLI | Not set up | `http://127.0.0.1:18090/v1` | OpenAI Responses (`/v1/responses`) |
| Any other OpenAI-compatible client | `http://127.0.0.1:18082/v1` | `http://127.0.0.1:18086/v1` | Chat Completions or Responses |
| Model name | `qwen4-heretic-tyne-kor` | `qwen4-35b-a3b-tyne-kor-multilingual` | |

With Strata, `./strata/launch.sh` starts the model server and both bridges, and `./strata/stop.sh` stops all three.

### ARTEX

Enter these values in an ARTEX LLM profile. This repository does not change ARTEX settings for you.

| Setting | llama.cpp | Strata |
|---|---|---|
| API format | openai-responses | openai-responses |
| Base URL | `http://127.0.0.1:18082/v1` | `http://127.0.0.1:18091/v1` |
| Model | `qwen4-heretic-tyne-kor` | `qwen4-35b-a3b-tyne-kor-multilingual` |
| API key | A placeholder such as `local-no-key` | Same |
| Context window | 64K or less | 64K or less |
| Thinking / reasoning effort | enabled / low | enabled / low |

If the profile says `high`, the bridge lowers it to `low` before forwarding. In our measurements `low` matched `high` on accuracy in half the time, while turning reasoning off cut code-analysis accuracy sharply.

What the bridge changes: it fills in the empty array-item schemas of `add_intent`, `set_goals`, `set_constraints` and `add_task_scope`, and gives `record_fact` a fixed facts array, so the model's tool arguments come out in the shape ARTEX accepts. See [docs/artex-integration.md](docs/artex-integration.md).

### Codex CLI

Codex runs on the Strata configuration. Install the profile once, then start Codex with it from any directory.

```bash
./strata/codex.sh --install-profile
```

```bash
codex -p strata
```

The first command writes `~/.codex/strata.config.toml`, a profile of its own that is layered on top of your existing Codex config (approval policy, sandbox mode, MCP servers and plugins set there still apply). It contains:

```toml
model = "qwen4-35b-a3b-tyne-kor-multilingual"
model_provider = "strata"
model_catalog_json = "/path/to/qwen4-35b-macos/strata/codex/models.json"
model_context_window = 65536
model_auto_compact_token_limit = 49152
model_reasoning_effort = "low"
web_search = "disabled"

[features]
apps = false
plugins = true

[model_providers.strata]
name = "Local Strata Qwen4"
base_url = "http://127.0.0.1:18090/v1"
wire_api = "responses"
requires_openai_auth = false
supports_websockets = false
```

- **Why a bridge.** With every MCP and plugin tool declared up front the request is far larger than a 64K context, so `models.json` turns on Codex's tool search. Codex then puts the tools it found into the conversation as `tool_search_output` items, which only OpenAI's servers read; the bridge copies them into the request's `tools` list.
- **What works.** Reading and editing files, shell commands, network access from the shell, MCP tools found by tool search, plugin skills, and automatic compaction were each run on the local model.
- **What does not.** Codex's built-in web search and image input are OpenAI-hosted and are off. Account connectors (apps) are off on purpose. A new session reads about 15K tokens of prompt first, which takes 20–70 s.

Details, limits and what was tested are in [docs/strata.md](docs/strata.md#connecting-codex-cli-optional).

## Changing settings

**llama.cpp**: defaults are in [config/default.env](config/default.env). Put only the values you change in `config/local.env`, or pass them as environment variables at launch. Precedence: environment variable > `local.env` > `default.env`.

```bash
cp config/local.env.example config/local.env
```

```bash
QWEN4_SLOTS=1 ./launch.sh
```

**Strata**: defaults are in [strata/settings.json](strata/settings.json). Put only the values you change in `config/strata.local.json`, rewrite the serving config, and restart the server.

```bash
cp config/strata.local.json.example config/strata.local.json
```

```bash
./strata/install.sh --step config
```

| Commonly changed | llama.cpp | Strata |
|---|---|---|
| Parallel requests (slots) | `QWEN4_SLOTS` | `slots` |
| Context per slot | `QWEN4_CONTEXT` | `context` |
| MTP on/off | `QWEN4_SPEC_MODE` (`mtp` / `none`) | `mtp` (`true` / `false`) |
| Default reasoning effort | `QWEN4_REASONING_EFFORT` | `reasoning_effort` |
| Reasoning effort cap | `QWEN4_REASONING_EFFORT_CAP` | `reasoning_effort_cap` |

For solo use in the web UI, one slot is 20–30% faster per request. When requests overlap, as with ARTEX, two slots give more total throughput. Every key is described in [docs/configuration.md](docs/configuration.md) (llama.cpp) and [docs/strata.md](docs/strata.md) (Strata).

If you already have the model files, set `QWEN4_MODELS_DIR=/absolute/path/to/models` in `config/local.env` and both configurations use that folder.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `Python 3.14+ is required` | Python is too old. Install 3.14 or later, or point `QWEN4_PYTHON` at one |
| Install stops midway, network error | Run the same install command again. Downloads resume |
| `Size/SHA256 mismatch` | A downloaded file differs from the pinned value. Delete the `.partial` file named in the message and run again |
| `... needs about 32 GiB free` | Not enough disk for the Strata prepare step. Free space and run again |
| `Port 18082 is in use` / `Strata is running on port 18086` | The other configuration is running. Stop it first (`./stop.sh` or `./strata/stop.sh`) |
| The newest Strata release fails at some step | Install the last validated versions into a new folder: `QWEN4_STRATA_HOME=/new/path ./strata/install.sh --pinned`. See [docs/strata.md](docs/strata.md) |
| ARTEX connection test times out right after launch | The model is still loading. Test again once loading finishes |
| Occasional stalls of a few seconds, slow first request | Memory pressure. Close memory-heavy apps such as browsers and virtual machines |
| You want to move the Strata install folder | The config contains absolute paths, so do not move it. Set `QWEN4_STRATA_HOME` to the new location and install again (model files are reused) |

## Repository layout

```text
scripts/      llama.cpp install (install.sh), model download and verification
launch.sh     llama.cpp launch; stop.sh stops it
strata/       Strata install, launch, stop, settings (settings.json)
strata/codex/ Codex profile, model catalog and tool bridge
compat/       ARTEX bridge (compatibility proxy) shared by both configurations
config/       defaults and examples for personal settings
manifests/    pinned revisions and SHA-256 of downloaded and produced files
bench/        benchmarks: speed, cache, reasoning effort; chart data and the script that draws docs/img/
docs/         detailed documentation
tests/        tests that run without the model
AGENTS.md     instructions for an AI agent asked to install, start or connect this project
```

The folders created by installing (`models/`, `bin/`, `downloads/`, `logs/`, `results/`, `strata-home/`) are not committed. Model weights, binaries, logs, conversations and credentials are never part of the repository.

## Further reading

- [Strata configuration: install steps, settings, verification scope](docs/strata.md)
- [llama.cpp configuration: settings and behaviour](docs/configuration.md)
- [ARTEX connection and tool compatibility](docs/artex-integration.md)
- [Codex CLI connection, limits and what was tested](docs/strata.md#connecting-codex-cli-optional)
- [Benchmarks](docs/benchmarks.md)
- [Pinned artifacts and sources](docs/artifacts.md)
- [Third-party notice: the Codex base prompt](NOTICE.md)

## Tests and verification scope

```bash
python3 -m unittest discover -s tests
```

The tests need no model, no ARTEX and no credentials. `tests/fixtures/coding` is sample code that reproduces a failure, so the tests in that folder fail on purpose.

- The llama.cpp configuration is the setup that was in production use. Downloading, verifying and running the engine archive was confirmed from a fresh clone; downloading the whole model again and serving it was not repeated.
- The Strata configuration was verified by running the install script into an empty folder, on 2026-12-09 with the newest release (Strata v0.2.29) from the original shards onward: the prepared files (22 GB), the merged model (23 GB), the pack and the serving config matched the installation in use. The newest release was then started from that folder with `strata/launch.sh`: the model loaded, the functional checks passed, and speed matched the installed version ([benchmarks](docs/benchmarks.md)). A whole ARTEX task has not been run on it. The exact scope is in [docs/strata.md](docs/strata.md#what-was-verified-and-what-was-not).
