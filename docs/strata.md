# Running on Strata

**English** | [한국어](strata.ko.md)

This configuration runs the same Tyne-kor Qwen4 Q4_K_M model on the Metal engine of [Strata](https://github.com/Niko1221/Strata). The Korean LoRA is merged into the output head, and Strata's official MTP draft layer is attached. It shares the repository and the models folder with the llama.cpp configuration, but **the two servers are never run at the same time** (two copies of the model do not fit in 36 GB of RAM).

```text
Web   → 127.0.0.1:18086 Strata server → Metal GPU
ARTEX → 127.0.0.1:18091 compatibility bridge (compat/proxy.py) → 18086
Codex → 127.0.0.1:18090 tool bridge (strata/codex) → 18086
```

## Install

```bash
git clone https://github.com/blackmoon321/qwen4-35b-macos.git
cd qwen4-35b-macos
./strata/install.sh
./strata/launch.sh
```

The requirements are the same as for the llama.cpp configuration (minimum Apple M3 or later, 36 GB RAM or more, Python 3.14+). On top of the 35 GB model download you need **about 27 GB for Strata's prepared files plus 5 GB of headroom**. The merged model is made as an APFS clone and takes only 0.5 GB more.

`install.sh` runs the nine steps below in order. Each step checks its own result first and is skipped when already done, so if the install stops midway, run the same command again and it continues.

| Step | What it does | Verification |
|---|---|---|
| `models` | Downloads the two Tyne GGUF shards and the LoRA | Pinned revision, size, SHA-256 |
| `llama-tools` | Installs the llama.cpp b12987 archive (for the merge tools `llama-export-lora` and `llama-quantize`) | SHA-256 of the archive and the binary |
| `terminal` | Installs Strata Terminal with Strata's official `install.sh`, from the newest release (or the pinned one with `--pinned`) | SHA-256 of the install script against the release; Strata's own checksum and signature checks |
| `prepare` | Strata's `setup.py` fetches the Metal engine of that release and prepares the model in the engine's format (`trunk40.gguf`, pack) | Strata's own package checks; trunk and expert-profile hashes compared with the validated build |
| `merge` | Extracts the output head alone, merges the LoRA into it (F16), quantizes to Q8_0, and replaces only the output-head bytes in a copy of the trunk | SHA-256 of the head before the merge, as F16 and as Q8; sampled numerical check |
| `pack` | Rebuilds the Strata pack from the merged trunk | SHA-256 of nine pack files |
| `mtp` | Downloads the draft layer (`Qwen4-35B-A3B-MTP.strata`, 375 MB) the installed Strata specifies and converts it for the Metal engine | Size and SHA-256 from the installed Strata (from the manifest with `--pinned`) |
| `config` | Writes the serving config from `strata/settings.json` | Equal to the expected config |
| `cleanup` | Removes what only the merge read: the prepared `trunk40.gguf` and the pack of the model without the LoRA | Runs only after `merge` and `pack` are verified |

The server reads the merged trunk, the merged pack, the second original shard and the draft layer. The prepared trunk and the merged trunk are one APFS clone pair, so before `cleanup` the folder shows two 23 GB files that share all but 0.5 GB on disk; removing the prepared one frees about 1.3 GB together with its pack, and leaves one file per thing the server uses. To merge again (for example with another LoRA), move the merged trunk away and run `install.sh`: `prepare` rebuilds the trunk from the original shards.

```bash
./strata/install.sh --check              # report the state of each step; change nothing
./strata/install.sh --step config        # run a single step
./strata/install.sh --check --full-hash  # also compare the SHA-256 of the 23 GB trunk (about 2 min)
```

The hashes of the validated build are in [manifests/strata.json](../manifests/strata.json). With `--pinned`, the install stops if the hash of a produced file differs from them (`--allow-hash-mismatch` lets it continue). With the newest release a difference is reported and the install goes on. In both cases the numerical check of the merge must pass.

### Which Strata version gets installed

A new install takes **the newest Strata release**. The installer looks up the newest release, reads that release's own files (`SHA256SUMS.txt`, `install-manifest.txt`, `strata-feed.json`) to find the Mac Terminal and Metal engine versions, checks Strata's install script against the release's checksum, and records what it installed in `strata-home/release.json`. The draft-layer file is the one the installed Strata itself pins, so a newer Strata brings the draft layer it was released with.

Later runs in the same home keep using the recorded release; they do not move to a newer one on their own. Every Strata tool is given that release's feed (`STRATA_UPDATE_FEED`), so the Terminal, the engine and the tools stay from one release. To move an existing install to a newer Strata, install into a new folder (`QWEN4_STRATA_HOME=/new/path ./strata/install.sh`), compare, and switch. Do not run `strata update` inside an installed home.

```bash
./strata/install.sh            # newest Strata release
./strata/install.sh --pinned   # the versions pinned in manifests/strata.json (release v0.2.28, Control 0.1.75.2, engine 0.1.75.1)
```

`--pinned` installs the exact versions the hashes in `manifests/strata.json` were recorded with, and stops if a produced file differs from them. With the newest release there is nothing to hold a newer Strata to, so produced files are compared with those hashes and the result is reported, and what decides is the numerical check of the merge. If the newest release does not work with this setup, `--pinned` into a new folder gives the last validated combination.

### Reusing model files you already have

If the GGUF files are already downloaded, set `QWEN4_MODELS_DIR=/absolute/path/to/models` in `config/local.env`. Strata is installed in `strata-home/` inside the repository by default (ignored by Git); `QWEN4_STRATA_HOME` changes that. The install writes nothing outside these two folders (nothing in `~/.local`, no global Python packages).

By default nothing lives outside the repository folder: models in `models/`, Strata in `strata-home/`. If you move the models folder later (or stop using `QWEN4_MODELS_DIR`), stop the server, move the files, run `./strata/install.sh --step config` and start it again; the serving config takes the model paths from the folder in use.

## Settings

Defaults are in [strata/settings.json](../strata/settings.json). Put only the values you want to change in `config/strata.local.json` and they override the defaults (example: [config/strata.local.json.example](../config/strata.local.json.example)). After a change, rewrite the serving config and restart the server.

```bash
./strata/install.sh --step config
./strata/stop.sh && ./strata/launch.sh
```

| Key | Default | Meaning |
|---|---|---|
| `slots` | 2 | Requests generated at the same time (engine `--batch`). About 0.85 GB per slot |
| `mtp` | true | Use the MTP draft layer (`--spec 3 --mtp <rt>`) |
| `context` | 65536 | Context per slot |
| `reasoning_effort` | low | Default when a request names no effort |
| `reasoning_effort_cap` | low | Cap the ARTEX bridge puts on the effort a request asks for. `none` means no cap; `off` turns reasoning off for every request |
| `conversation_cache_min_free_mib` | 512 | RAM to leave free when parking a conversation in the cache. The engine's default is 2560 |
| `vram_reserve_mib` | 512 | GPU memory the engine keeps free |
| `codex_port` | 18090 | Port of the Codex tool bridge |
| `undeclared_tool_calls` | call | What the server does with a well-formed call of a tool name the request did not declare. `call` hands it to the client; `text` (Strata's own default) returns it as text. See below |

To use another profile for a while, keep it in a separate file and name it: `QWEN4_STRATA_SETTINGS=/path/to/one-slot.json ./strata/install.sh --step config`.

### Why these values (M3-series Mac, 36 GB RAM, measured 2026-12-08)

- **`conversation_cache_min_free_mib` 512.** With about 2 GiB of RAM available, the default of 2560 ended every request with `skip parking`, so nothing was ever kept in the cache. When two conversations alternated, each prompt was read from the start every time. After lowering it to 512, prompt reuse in real ARTEX use rose from 38% to 81%.
- **`slots` 2.** ARTEX sent two overlapping requests for about 80% of the generation time. Sending two requests at once finished in 15.6–15.9 s instead of 18.8 s. In exchange, a request sent alone is 20–30% slower, and MTP drafting is off while both slots are generating. For solo use in the web UI, 1 is faster.
- **`mtp` true.** With one slot, generation speed rose from 41 to 47 tok/s for Korean, 45 to 59 for code, and 45 to 50 for English. Reading long prompts became 10–20% slower.
- **`reasoning_effort` low.** On the code-analysis evaluation low scored 87/88, high 85/88 and reasoning off 65/88, with mean times of 19 s / 34 s / 7 s.

The conditions and limits of these numbers are in [benchmarks.md](benchmarks.md).

### Easy mistakes in the config

`render_config.py` handles these, but you need to know them when editing the config file by hand.

- With `"drafting": "off"` or `"mtp": false` the server strips `--mtp` from the engine arguments. To turn MTP on both must be `"mtp"` / `true`.
- The config key `qwen4_mtp` is ignored for this model name (a custom name). `--mtp <rt>` must be put in `args` directly.
- The Tyne MTP GGUF for llama.cpp (Q8_0) cannot be used on the Metal engine. Strata's `.strata` draft layer has to be converted.
- The converted `mtp-q2_0.gguf` refers to the original `.strata` by absolute path. Do not delete or move the original in `mtp-source/`.
- The config Strata writes also contains absolute paths. Moving the Strata home folder is not supported: set `QWEN4_STRATA_HOME` to the new location and install again (model files are reused).

## Launch and stop

```bash
./strata/launch.sh        # start the server and the two bridges; the model loads in about 1 min; Ctrl+C stops them
./strata/stop.sh          # ask it to stop, from another terminal
./strata/strata.sh models # run Strata's own CLI against this installation
```

`launch.sh` does not start while the ports of the llama.cpp configuration (18082, 18084) are in use. If Strata is already serving on 18086 it prints the address and exits. In neither case does it stop another process.

Logs are in `logs/` inside the Strata home. `strata-engine.log` records prompt reuse and generation speed for every request.

```text
strata serve: prompt 14964 tokens = 12986 reused + 1978 read in 3239 ms (610.7 tok/s), 120 generated in 2442 ms (49.1 tok/s), drafts accepted 63 of 112
```

Right after start, the lines `MTP draft layer from ...mtp-q2_0.gguf` and `2 batch slots` show that MTP and the slots are in effect.

## Connecting ARTEX

| Setting | Value |
|---|---|
| API format | openai-responses, streaming |
| Base URL | http://127.0.0.1:18091/v1 |
| Model | qwen4-35b-a3b-tyne-kor-multilingual |
| Context window | 64K |
| Thinking / effort | enabled / low |

The bridge is the same `compat/proxy.py` as in the llama.cpp configuration (tool-schema repair, reasoning-effort cap). It loads no model of its own. Change the ARTEX profile in ARTEX itself; this repository does not modify ARTEX.

## Connecting Codex CLI (optional)

There are two ways to start Codex on the local model. Both use the same settings (`strata/codex/launch.py`).

```bash
./strata/codex.sh --install-profile    # once: writes ~/.codex/strata.config.toml
codex -p strata                        # from then on, in any directory
```

```bash
/path/to/qwen4-35b-macos/strata/codex.sh    # without a profile: the settings are passed for that run only
```

For a model name it does not know, Codex turns tool search off and sends every tool at once, which makes the input about 210K tokens and overflows 64K. `strata/codex/models.json` turns tool search on, and `tool_proxy.py` adds only the tools found by search to the request's tool list. `launch.sh` starts that tool bridge on `codex_port` (18090) together with the server, so the profile works whenever the server is running.

`~/.codex/config.toml` is never modified: the profile is its own file and is layered on top of your base Codex config, so the approval policy, sandbox mode, MCP servers and plugins set there still apply. Run `--install-profile` again after changing `context`, `reasoning_effort` or `codex_port`, or after moving the repository folder. A `strata.config.toml` that this repository did not write is left unchanged.

Apps (the account connectors such as Notion and Google Drive) are turned off for the local model: `features.apps = false`. In testing, the model sometimes called an unrelated tool with a dummy `placeholder` argument (3 of 9 runs), and with apps on two of those calls went to connected accounts. MCP servers and plugin skills stay available and are found by tool search.

What was run on the local model, each in a fresh session: reading and editing files, creating and editing several files, shell and network access, MCP tool calls found by tool search (`filesystem`, `node_repl`), a plugin skill used end to end (an `.xlsx` built with the spreadsheets skill), automatic compaction (triggered at 47K tokens, all 18 remembered items correct afterwards) and the read-only sandbox refusing a write. Not working or not reliable: the built-in web search and image input are unavailable, Codex offers no plan tool in this configuration, and spawning a sub-agent worked once and once failed because the model wrote the tool name wrong, which left the call as text in the answer.

**A call written under a wrong tool name.** The model occasionally writes a tool name that does not exist (seen: `exec` for `exec_command`, right after a compaction; 2 of 113 requests). With `undeclared_tool_calls` at `text`, Strata returns the call as the text the model wrote, the client reads that as a finished answer, and the turn ends with `<tool_call>` on screen and nothing run. With `call`, the client receives the call under the name the model wrote (nothing is guessed), answers with its own unknown-tool error, and the turn goes on. Checked on 2026-12-09: Strata's parser turns the exact text of the stuck session into a call in `call` mode; Codex answers `unsupported call: exec` and continues, running nothing; ARTEX's agent loop answers `Error: unknown tool "exec"` (read in its code, not run); and after either error the model called `exec_command` in 8 of 8 runs on the live server. Not checked: such a slip happening by itself in a live Codex or ARTEX session, since the model would not misname a tool on request. A call whose markup is broken (an unclosed tag) is still returned as text in either mode. This repository sets `call`. To go back to Strata's own default, put `{"undeclared_tool_calls": "text"}` in `config/strata.local.json`, run `./strata/install.sh --step config` and restart.

Confirmed with Codex CLI 0.174.0 on 2026-12-09: with the profile, Codex read a file and answered, and edited a file and verified the change by running it. The first request of a session carried about 15.6K tokens (base prompt and tool definitions), which took 20 to 70 s to read; later requests in the same session reused it and read in about 1 s. Generation was 37 to 55 tok/s.

## Benchmark scripts

Run them while the server is up. Results are saved in `results/` (ignored by Git).

```bash
python3 bench/bench_mtp.py <label>          # generation speed on three fixed prompts
python3 bench/bench_cache.py <label>        # prompt reuse when two conversations alternate
python3 bench/bench_concurrent.py <label>   # two requests sent at the same moment
python3 bench/eval_effort.py <label>        # accuracy and time of reasoning effort low/high/off (10-15 min)
```

## What was verified and what was not

This repository's `install.sh` was run for real into an empty folder, twice.

- **2026-12-09, newest release (Strata v0.2.29: Control 0.1.77, Metal engine 0.1.77).** Every step ran from scratch, including building the 22 GB trunk from the original shards. The whole install took about 2 minutes 20 seconds with the model files already downloaded. The SHA-256 of the prepared trunk, the merged trunk (23 GB), nine pack files and the expert profile equal the hashes recorded in the manifest. The serving config differs from the installation in use only in the log path, and the arguments the server passes to the engine are the same. The draft layer is the newer file that this Strata specifies (SHA-256 `33251c4b…`), not the earlier one the installation in use has (`a88c15d2…`).
- **2026-12-08, pinned versions (Strata v0.2.28: Control 0.1.75.2, engine 0.1.75.1).** The `terminal`, `merge`, `pack`, `mtp` and `config` steps ran from scratch and matched the installation in use; the `prepare` step reused a trunk that already existed.
- The prepared trunk came out byte-identical from two independent builds with two Strata versions, so the manifest's hashes hold for both.

- **2026-12-09, the newest release loaded and served.** The server in use was stopped, the newest release was installed into an empty folder, started with `strata/launch.sh` (model loaded in 68 s, MTP and 2 slots in effect, ARTEX bridge up), measured, and stopped with `strata/stop.sh`. Korean, JSON, tool-call and Responses API checks passed, the conversation cache reused prompts, and generation speed was the same as the installed version within noise, with slightly more drafts accepted. The numbers are in [benchmarks.md](benchmarks.md).

Not verified:

- The pinned versions (`--pinned`) have not been loaded from a newly installed folder; they are the same versions as the installation that has been in use.
- A whole ARTEX task has not been run on the newest release.
- The full download (35 GB of model files) was not repeated. The download code is the same one the llama.cpp configuration uses.

## Sources

- Strata release: <https://github.com/Niko1221/Strata/releases/tag/v0.2.28>
- Draft layer: <https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata>
- Why the LoRA is merged (the Metal engine has no option to load one at runtime): <https://github.com/Niko1221/Strata/issues/8232>
- Merge tool: <https://github.com/ggml-org/llama.cpp/blob/b12987/tools/export-lora/export-lora.cpp>
