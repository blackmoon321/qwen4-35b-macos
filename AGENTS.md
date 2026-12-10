# Instructions for AI agents

This file is for an AI coding agent (Codex, Claude Code, opencode, Cursor and the like) that a person has asked to install, start, check or connect this project. Follow it step by step and report what you did. The README has the same facts for people.

The project runs Qwen4 35B on an Apple Silicon Mac with one of two engines, and serves it to a web page, to Codex CLI and to ARTEX.

## Rules

- Work only inside this repository folder. The installers write nothing outside it. Never use `sudo`, never install Python packages or other software yourself.
- **Ask the person first** before: starting a download of the model (35 GB), running `./strata/codex.sh --install-profile` (it writes one file under `~/.codex/`), deleting anything under `models/` or `strata-home/`, or using `--pinned` or `--allow-hash-mismatch`.
- Run one engine at a time. Two copies of the model do not fit in memory; each launch script refuses to start while the other engine is serving.
- Do not edit `manifests/` (pinned revisions and hashes), and do not move `strata-home/` (its config holds absolute paths).
- If you are yourself running on this local model (your endpoint is `127.0.0.1:18086`, `18090`, `18091` or `18082`), do not stop or restart the server: you would cut off your own session. Tell the person to do it.
- When a command fails, quote its message as it is and look it up in the troubleshooting table of the README before trying anything else. Do not work around a failed verification.

## Ports

| Port | What listens there |
|---|---|
| 18086 | B: the Strata model server and its web page |
| 18091 | B: the ARTEX bridge |
| 18090 | B: the Codex bridge |
| 18082 | A: the ARTEX bridge and web page in front of llama.cpp |
| 18084 | A: the llama.cpp model server itself (internal; clients use 18082) |

## Status only

When the person only wants to know the state, run nothing but these and change nothing. Sections 2 to 7 are for installing and starting.

```bash
./strata/install.sh --check
```

```bash
ls bin/llama-b12987/llama-server models/
```

```bash
lsof -nP -iTCP:18082 -iTCP:18084 -iTCP:18086 -iTCP:18090 -iTCP:18091 -sTCP:LISTEN
```

```bash
curl -s http://127.0.0.1:18086/health
```

```bash
curl -s http://127.0.0.1:18082/health
```

```bash
curl -s http://127.0.0.1:18091/__compat/info
```

```bash
curl -s http://127.0.0.1:18090/_local_tool_proxy_health
```

- **Engine B installed?** `--check` prints two header lines (`Strata home:`, `Models:`) and then one line per step. Exit status 0 with every step line starting `[ok]` means installed; a `[todo]` line (exit status 1) names a step that is not done. It writes nothing. In the `terminal` line, `(latest)` means the newest Strata release was installed and `(pinned)` the versions fixed in `manifests/strata.json`.
- **Engine A installed?** There is no check command. It is installed when `bin/llama-b12987/llama-server` exists and `models/` holds the two `...Q4_K_M-0000N-of-00002.gguf` files and `qwen4-multilingual-fix.gguf`.
- **`lsof`** lists what is listening. Its exit status is 1 whenever one of the named ports has no listener, so ignore the status and read the output; no output means nothing is running.
- **`curl -s`** prints nothing when nothing is listening (exit status 7): that means "not running", not an error to fix. Engine B's health answer contains `"service": "strata"` and, once the model is in memory, `"loaded": true`. The last two commands answer only when the ARTEX bridge and the Codex bridge are up.

## 1. Choose the engine

If the person did not say, ask. A short guide:

| | A. llama.cpp | B. Strata |
|---|---|---|
| Choose it for | Fast start, many other apps open | Codex CLI, or long agent conversations that alternate |
| Disk | about 36 GB | about 70 GB free recommended |
| Codex CLI | not set up | supported |

## 2. Check the requirements

These are gates for a new install. Run them and stop with a clear message if one is not met; do not try to fix the machine yourself. For a system that is already installed, the free-disk figures no longer apply.

```bash
uname -sm
```

```bash
sysctl -n hw.memsize
```

```bash
python3 --version
```

```bash
df -g .
```

```bash
lsof -nP -iTCP:18082 -iTCP:18084 -iTCP:18086 -iTCP:18090 -iTCP:18091 -sTCP:LISTEN
```

- `uname -sm` must print `Darwin arm64`.
- Memory must be 36 GB or more (`hw.memsize` of 38654705664 or more).
- Python must be 3.14 or later. If `python3` is older but a newer one exists elsewhere, prefix the commands below with `QWEN4_PYTHON=/absolute/path/to/python3`.
- Free disk: 36 GB for A, 70 GB for B.
- A port that is already listening means a server is running. Find out whether it is this project before doing anything: see "Status only" above. `lsof` exits with status 1 when some of the ports are free, which is the normal case.

## 3. Install

```bash
./scripts/install.sh
```

```bash
./strata/install.sh
```

Use the first for A, the second for B.

- The model download is 35 GB and can take from tens of minutes to hours. Start the installer so that it outlives your command timeout (in the background, output to a file), then read the file from time to time and tell the person how far it is.
- The install resumes. If it stops, run the same command again; finished steps are skipped and downloads continue.
- For B, this reports the state of each of the nine steps and changes nothing:

```bash
./strata/install.sh --check
```

After the two header lines, every step line must start with `[ok]` (exit status 0). A line starting with `[todo]` names the step that is not done.

## 4. Start the server

The launch scripts stay in the foreground until stopped, so start them in the background and wait for the health check.

Engine B (Strata):

```bash
mkdir -p strata-home/logs && nohup ./strata/launch.sh > strata-home/logs/strata-stack.out 2>&1 < /dev/null &
```

```bash
curl -s http://127.0.0.1:18086/health
```

Engine A (llama.cpp):

```bash
mkdir -p logs && QWEN4_HOST=127.0.0.1 nohup ./launch.sh > logs/stack.out 2>&1 < /dev/null &
```

```bash
curl -s http://127.0.0.1:18082/health
```

- B is ready when the health answer contains `"loaded": true`. Loading takes about one minute; poll every few seconds for up to four minutes, then read `strata-home/logs/strata-stack.out` and `strata-home/logs/strata-engine.log`.
- A is ready when the health request answers; if it does not, read `logs/stack.out` and `logs/model.log`.
- `QWEN4_HOST=127.0.0.1` keeps engine A on this Mac only. Without it that port listens on every network interface, with no login. Leave it out only if the person asks for access from other devices.

## 5. Check that it answers

Send one request and show the person the answer. For A use port `18082` and model `qwen4-heretic-tyne-kor`.

```bash
curl -s http://127.0.0.1:18086/v1/chat/completions -H 'Content-Type: application/json' -d '{"model":"qwen4-35b-a3b-tyne-kor-multilingual","messages":[{"role":"user","content":"Introduce yourself in one sentence."}],"max_tokens":200}'
```

## 6. Connect the tools

Give the person the addresses that apply to the engine you started.

| Client | A. llama.cpp | B. Strata |
|---|---|---|
| Web chat page | `http://127.0.0.1:18082/` | `http://127.0.0.1:18086/` |
| ARTEX base URL (API format `openai-responses`) | `http://127.0.0.1:18082/v1` | `http://127.0.0.1:18091/v1` |
| Codex CLI | not set up | `codex -p strata` |
| Other OpenAI-compatible clients | `http://127.0.0.1:18082/v1` | `http://127.0.0.1:18086/v1` |
| Model name | `qwen4-heretic-tyne-kor` | `qwen4-35b-a3b-tyne-kor-multilingual` |

- **Codex CLI (B only).** After the person agrees, run the command below once. It writes `~/.codex/strata.config.toml` and never edits `~/.codex/config.toml`. From then on the person starts Codex on the local model with `codex -p strata`.

```bash
./strata/codex.sh --install-profile
```

- **ARTEX.** You cannot set it up from here. Tell the person to enter the base URL and model name above in an ARTEX LLM profile, with API format `openai-responses`, any placeholder as the API key, a context window of 64K or less, and reasoning effort low.
- No address checks a login or an API key.

## 7. Stop

```bash
./strata/stop.sh
```

```bash
./stop.sh
```

The first stops B (the model server and both bridges), the second stops A.

## Changing settings

- B: put only the changed keys in `config/strata.local.json` (see `config/strata.local.json.example` and the table in `docs/strata.md`), run `./strata/install.sh --step config`, then stop and start the server.
- A: put the changed values in `config/local.env` (see `config/local.env.example` and `docs/configuration.md`), then stop and start the server.

## What to report at the end

- Which engine is installed and running, and the result of the health check and of the test request.
- The addresses and the model name the person should use.
- Anything you did not do, and anything that failed, with the message as it was printed.

## If you are asked to change this repository

- Run the tests before and after: `python3 -m unittest discover -s tests`. They need no model. The files under `tests/fixtures/coding` fail on purpose.
- Documentation is English by default with a Korean version beside it (`*.ko.md`); change both.
- The repository is public. Do not add user names, home-folder paths, e-mail addresses, host names, tokens or the exact machine it was measured on. Model files, logs and everything under `models/`, `strata-home/`, `logs/` and `results/` stay out of Git.
