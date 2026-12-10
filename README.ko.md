# Qwen4 35B on macOS: Codex와 ARTEX에서 쓰는 local model

[English](README.md) | **한국어**

Apple Silicon Mac에서 local LLM을 돌려, cloud API 없이 **Codex CLI**와 **ARTEX**의 model로 쓰는 구성입니다. Model은 **Qwen4 35B (Tyne-kor Heretic Q4_K_M) + 한국어 보정 LoRA + MTP**이고, web chat 화면과 OpenAI 호환 client에서도 그대로 쓸 수 있습니다.

Codex나 ARTEX 같은 agent 도구는 cloud model에 맞춰 만들어져 있어서, local model server가 그 request를 그대로는 받아 주지 못합니다. Tool 정의가 model이 틀리기 쉬운 형태로 오거나, server가 읽지 않는 자리에 들어 있기 때문입니다. 이 repository는 model과 함께 **그 차이를 메우는 작은 bridge 두 개**를 설치해서, 두 도구가 local model로 tool을 호출하고 파일을 고치고 긴 작업을 이어 가게 합니다.

Repository를 clone하고 install script 하나를 실행하면 engine과 model을 받아 검증하고 실행 준비까지 끝냅니다. 같은 model을 **두 가지 engine** 중 하나로 실행하며, 둘 다 이 repository에 들어 있습니다.

```bash
git clone https://github.com/blackmoon321/qwen4-35b-macos.git
cd qwen4-35b-macos

# A. llama.cpp로 실행
./scripts/install.sh && ./launch.sh

# B. Strata로 실행
./strata/install.sh && ./strata/launch.sh
```

## AI agent에게 맡기기

명령을 직접 실행하지 않아도 됩니다. 아래 문장 중 하나를 coding agent(Codex, Claude Code, opencode, Cursor 등)에게 주면 나머지는 agent가 합니다. Repository에 들어 있는 [AGENTS.md](AGENTS.md)가 agent에게 무엇을 확인하고, 어떤 명령을 실행하고, 35GB download와 model loading을 어떻게 기다리고, 무엇을 먼저 물어봐야 하는지 알려 줍니다.

Strata로 설치하고 실행:

```text
https://github.com/blackmoon321/qwen4-35b-macos 를 clone한 뒤, AGENTS.md를 따라 Strata 기반으로 설치하고 실행해 줘.
```

llama.cpp로 설치하고 실행:

```text
https://github.com/blackmoon321/qwen4-35b-macos 를 clone한 뒤, AGENTS.md를 따라 llama.cpp 기반으로 설치하고 실행해 줘.
```

Codex에서 local model 쓰기:

```text
qwen4-35b-macos 폴더에서 AGENTS.md를 따라 local model용 Codex profile을 설치해 줘.
```

상태 확인:

```text
qwen4-35b-macos 폴더에서 설치 상태와 server가 떠 있는지 알려 줘. 아무것도 바꾸지 마.
```

Server 시작과 연결 값 확인:

```text
qwen4-35b-macos 폴더에서 Strata server를 시작하고, Codex와 ARTEX 연결 값을 알려 줘.
```

- 첫 설치는 다른 model로 도는 agent가 해야 합니다. Local model이 아직 없기 때문입니다. Local model로 도는 agent에게 자기가 쓰고 있는 server를 끄거나 재시작하라고 시키지는 마세요.
- Agent는 download를 시작하기 전과 Codex profile을 `~/.codex/`에 쓰기 전에 물어봅니다. 그 밖의 것은 모두 repository 폴더 안에서 끝납니다.
- Codex와 opencode는 `AGENTS.md`를 알아서 읽습니다. 그렇지 않은 agent에게는 요청에 "AGENTS.md를 따라"를 넣어 주세요.

## 어떤 방식인가

```text
                      ┌──────────────── 이 repository가 설치·실행하는 범위 ────────────────┐
 Web browser ───────▶ │ ─────────────────────────────────────────────┐                     │
                      │                                              ▼                     │
 ARTEX ─────────────▶ │  ARTEX bridge (compat/proxy.py)        ─▶  model server  ─▶  GPU   │
                      │  · ARTEX tool schema 보완                  (llama.cpp 또는          │
                      │  · reasoning effort 상한                    Strata, Metal)          │
                      │                                              ▲                     │
 Codex CLI ─────────▶ │  Codex bridge (strata/codex/tool_proxy.py) ──┘                     │
                      │  · Codex가 tool search로 찾은 tool을 선언          (Strata 전용)    │
                      └────────────────────────────────────────────────────────────────────┘
```

Memory에 올라가는 model은 하나입니다. Bridge는 작은 local HTTP 중계 프로그램(Python 표준 library만 사용, 각각 memory 약 3MB)으로, request를 다듬어 model server로 넘기고 응답은 바꾸지 않고 그대로 흘려보냅니다. llama.cpp 구성에서는 web 화면도 ARTEX bridge port로 나갑니다.

- **Model은 Mac 안에서만 돕니다.** Model server는 `127.0.0.1`에만 열리고, 외부 API를 호출하지 않습니다.
- **Model 파일은 repository에 없습니다.** 설치할 때 Hugging Face와 GitHub Releases에서 받으며, 받을 파일의 revision·크기·SHA-256이 `manifests/`에 고정되어 있습니다. 검증에 실패한 파일은 쓰지 않습니다.
- **Mac의 다른 곳을 건드리지 않습니다.** 설치는 이 repository 폴더(와 직접 지정한 models 폴더) 안에만 씁니다. Python package를 전역으로 설치하거나 `~/.local`에 쓰지 않습니다.
- **ARTEX와 Codex를 수정하지 않습니다.** ARTEX bridge는 local model이 틀리기 쉬운 tool 정의를 보완하고 reasoning effort를 `low`로 맞춥니다. Codex bridge는 Codex가 tool search로 찾은 tool을 request의 tool 목록에 넣습니다. Message, tool argument, response는 바꾸지 않고, `~/.codex/config.toml`도 고치지 않습니다.
- **설치는 이어서 됩니다.** Download가 끊기면 받은 데까지 이어 받고, 이미 끝난 step은 건너뜁니다. 멈추면 같은 명령을 다시 실행합니다.

## Engine 고르기

| | A. llama.cpp | B. Strata |
|---|---|---|
| 이런 경우에 | 다른 app을 많이 띄워 두고 쓸 때, 자주 껐다 켤 때 | ARTEX처럼 긴 대화가 여러 개 번갈아 이어질 때 |
| 장점 | 시작 10초, swap 부담 적음, 3 slot까지 가능 | Conversation cache(RAM + SSD)로 긴 prompt를 다시 읽지 않음 |
| 단점 | 대화가 번갈아 들어오면 prompt를 다시 읽는 일이 많음 | 시작 약 1분, memory를 더 빠듯하게 씀, disk 27GB 추가 |
| Disk | Model 35GB | Model 35GB + prepared 파일 27GB |
| Web UI | <http://127.0.0.1:18082/> | <http://127.0.0.1:18086/> |
| ARTEX용 Base URL | `http://127.0.0.1:18082/v1` | `http://127.0.0.1:18091/v1` |
| Codex CLI | 구성하지 않음 | `codex -p strata` (bridge: `http://127.0.0.1:18090/v1`) |
| Model name | `qwen4-heretic-tyne-kor` | `qwen4-35b-a3b-tyne-kor-multilingual` |
| 한국어 LoRA | 실행할 때 adapter로 적용 | 설치할 때 output head에 merge |
| 기본값 | 2 slot × 64K context, MTP, reasoning low | 2 slot × 64K context, MTP, reasoning low |

- Request 하나의 generation 속도는 둘이 비슷합니다(약 45~60 token/s, RAM 36GB의 M3 계열 Mac에서 측정. Chip 등급에 따라 달라집니다).
- **둘을 동시에 띄울 수는 없습니다.** RAM 36GB에 model 두 개가 들어가지 않아, 한쪽이 켜져 있으면 다른 쪽 launch script가 시작을 거부합니다. 둘 다 설치해 두고 번갈아 쓰는 것은 됩니다(model 파일을 공유).
- 숫자와 측정 조건은 [docs/benchmarks.ko.md](docs/benchmarks.ko.md)에 있습니다. 최종 설정끼리 같은 ARTEX task로 비교한 기록은 아직 없습니다.

## Benchmark

기본값을 정한 근거가 된 benchmark 네 가지입니다. 표, 측정 조건, 여기에 싣지 않은 측정은 [docs/benchmarks.ko.md](docs/benchmarks.ko.md)에 있습니다. 한 대의 장비에서 몇 번씩만 돌린 결과이므로 정확한 수치가 아니라 효과의 크기로 읽어 주세요. 그래프마다 주의 사항이 적혀 있습니다.

**두 engine.** Generation 속도는 거의 같고, 긴 prompt의 첫 token은 Strata가 더 빨리 나옵니다. 세 번째 항목은 답하는 속도가 아니라 server를 켤 때 한 번 걸리는 시작 시간입니다. llama.cpp는 model 파일을 memory에 연결만 해 두고 필요한 부분을 그때그때 읽어서 약 10초면 준비됩니다. Strata는 request를 받기 전에 expert를 memory로 먼저 읽어 들입니다(engine log의 시작 6번에서 67초 중 47~53초). 그 대신 이후에는 disk를 읽지 않고 답합니다.

<img src="docs/img/bench-engines.svg" width="560" alt="Bar chart. Generation speed on a short input: llama.cpp 47.3, Strata 46.1 tokens per second. Time to the first token of a 10,926-token prompt: llama.cpp 17.5 s, Strata 13.9 s. Start until ready: llama.cpp 10 s, Strata 67 s.">

**Reasoning effort.** `low`는 `high`와 같은 수준으로 check를 통과하면서 시간은 절반 정도였습니다. Reasoning을 끄면 가장 빠르지만 틀리는 경우가 훨씬 많았습니다.

<img src="docs/img/bench-reasoning-effort.svg" width="560" alt="Bar chart. Code-analysis checks passed of 88: low 87, high 85, off 65. Mean time per task: low 19.2 s, high 33.9 s, off 7.5 s.">

**MTP drafting.** MTP를 켜면 세 prompt 모두 generation 속도가 올랐고, code에서 가장 많이 올랐습니다.

<img src="docs/img/bench-mtp.svg" width="560" alt="Bar chart. Generation speed in tokens per second with MTP off and on: Korean explanation 41.2 and 47.3, Python code 44.7 and 59.6, English explanation 44.7 and 49.9.">

**실제 ARTEX 사용에서의 Strata conversation cache와 slot.** 이 repository의 기본값이 된 튜닝 뒤에는 prompt token 대부분을 cache에서 재사용했고, prompt 처리 시간이 약 40% 줄었습니다.

<img src="docs/img/bench-artex-tuning.svg" width="560" alt="Bar chart. Before and after tuning under real ARTEX use: prompt tokens reused 37.8% and 80.9%; long prompts re-read by more than half, of 176: 117 and 21; total prompt-processing time 2,948 s and 1,773 s.">

그래프는 [bench/charts.json](bench/charts.json)의 숫자로 `python3 bench/make_charts.py`가 그립니다.

## Conversation cache, KV cache, compaction

Strata 구성에서 agent 작업에 가장 큰 영향을 주는 부분이고, 위 네 번째 그래프의 배경입니다.

Model은 무언가를 쓰기 전에 prompt 전체를 먼저 읽어야 하고, 이 읽기가 느립니다. 이 구성에서는 20K token에 대략 1분입니다. 읽으면서 만들어지는 계산 결과가 **KV cache**입니다. 이것이 남아 있으면 이미 읽은 부분은 다시 읽지 않아도 됩니다.

| 이름 | 무엇인가 | 어디에 있나 |
|---|---|---|
| KV cache | Slot이 지금 처리 중인 대화에 대해, 지금까지 읽은 prompt의 계산 상태 | 각 slot 안. Slot 2개, 64K context에서 slot당 약 0.85GB. Memory에 맞추려고 8-bit로 저장(`--kv int8`) |
| Conversation cache | 쉬고 있는 대화의 KV cache를 떼어 보관해 두는 곳. 그동안 slot은 다른 대화가 씁니다 | 먼저 RAM(약 2GiB, 대화 4개까지. Engine이 남은 memory를 보고 크기를 정함), 그다음 SSD(`strata-home/data/conversation-spill/`, 재시작하면 비워짐) |

한 turn이 끝나면 engine이 그 대화의 KV cache를 보관(park)하고, 그 대화의 다음 request가 오면 slot으로 되돌려(restore) prompt에서 새로 붙은 부분만 읽습니다. Engine log에는 이렇게 찍힙니다: `prompt 25472 tokens = 24789 reused + 683 read`.

**이 repository가 바꾼 값은 하나입니다.** [strata/settings.json](strata/settings.json)의 `conversation_cache_min_free_mib`를 engine 기본값 2560 대신 512로 두었습니다. 대화를 보관하려면 RAM이 최소 이만큼 남아 있어야 한다는 값입니다. RAM 36GB인 Mac에 이 model을 올리면 약 2GiB가 남으므로, 2560에서는 한 번도 보관되지 않았고 번갈아 들어오는 두 대화가 turn마다 prompt를 처음부터 다시 읽었습니다. 512로 낮춘 뒤 실제 ARTEX 사용에서 prompt 재사용이 38%에서 81%로 올랐습니다. 바꾸려면 `config/strata.local.json`에 이 key를 넣고 `./strata/install.sh --step config`를 실행한 뒤 재시작합니다.

**Compaction은 cache와 반대로 작용합니다.** KV cache는 prompt의 첫 token부터 똑같은 부분까지만 재사용할 수 있습니다. Client가 compaction을 하면 지금까지의 대화가 요약문으로 바뀌므로 prompt가 앞부분부터 달라지고, 다음 request는 달라진 지점부터 다시 읽게 됩니다.

- **Compaction과 compaction 사이:** Turn마다 새로 붙은 부분만 읽습니다. 보통 수백 token입니다.
- **Compaction할 때:** 요약문을 쓰는 시간이 들고, 짧아진 prompt를 한 번 다시 읽습니다. Engine log에서 46K~47K prompt 뒤에 19K~21K prompt가 온 request는 재사용이 0이었고 읽는 데 54~57초 걸렸습니다. Prompt 크기가 줄어든 것으로 골라낸 것이고, log가 compaction이라고 표시하지는 않습니다.
- **기준이 어디인가:** 이 repository의 profile에서 Codex는 49,152 token에 compaction합니다(`model_auto_compact_token_limit`, 64K context의 75%). ARTEX는 자체 profile 설정을 따릅니다.
- **득실:** 기준을 낮추면 compaction이 잦아져 다시 읽는 일이 늘고, 높이면 횟수는 줄지만 prompt가 64K 한도에 가까워집니다.
- **같은 일이 일어나는 경우:** 새 session을 시작할 때, 그리고 Codex의 tool search로 prompt 맨 앞의 tool 목록이 바뀔 때입니다.

llama.cpp 구성도 KV를 8-bit로 저장하고(`QWEN4_KV_TYPE=q8_0`) RAM에 prompt cache를 둡니다(`QWEN4_CACHE_RAM`). SSD 단계는 없습니다.

## 요구 사양

| 항목 | 조건 |
|---|---|
| Mac | **최소 사양: Apple M3 이상, RAM 36GB 이상** |
| 도구 | Git, Python **3.14 이상** (`python3 --version`으로 확인) |
| Disk | llama.cpp 약 36GB, Strata는 약 70GB 여유 권장 |
| Network | 설치할 때만 필요 (Hugging Face, GitHub) |

Python이 3.14보다 낮으면 install script가 바로 알려 주고 멈춥니다. 다른 경로의 Python을 쓰려면 명령 앞에 `QWEN4_PYTHON=/absolute/path/to/python3`을 붙입니다. 설치된 Python을 upgrade하지는 않습니다.

## A. llama.cpp로 설치하기

```bash
./scripts/install.sh
```

1. llama.cpp `b12987` 공식 macOS binary를 받아 `bin/`에 풉니다.
2. Model GGUF shard 두 개(23.7GB, 11.5GB)와 한국어 LoRA(18MB)를 `models/`에 받습니다.
3. 받은 파일의 크기와 SHA-256을 확인합니다.

```bash
./launch.sh
```

Model을 load한 뒤 `LocalLLM listen: ...` 줄이 나오면 준비된 것입니다. Browser에서 <http://127.0.0.1:18082/>을 엽니다. 종료는 그 terminal에서 Ctrl+C, 또는 다른 terminal에서 `./stop.sh`입니다. Finder에서는 `launch.command`를 더블클릭해도 됩니다.

> **Network 노출 주의.** 이 구성의 proxy는 기본이 `0.0.0.0:18082`라서 같은 network의 다른 기기에서도 접속할 수 있고, login이나 API key 검사가 없습니다. 이 Mac에서만 쓰려면 `QWEN4_HOST=127.0.0.1 ./launch.sh`로 실행합니다.

## B. Strata로 설치하기

```bash
./strata/install.sh
```

아홉 step을 차례로 실행하고, step마다 `[ok]` 또는 `[run]`을 출력합니다. Model download를 빼면 몇 분 걸립니다.

| Step | 하는 일 |
|---|---|
| `models` | Model GGUF shard 두 개와 LoRA를 받습니다 (A에서 이미 받았으면 건너뜀) |
| `llama-tools` | LoRA merge에 쓰는 llama.cpp tool을 받습니다 |
| `terminal` | Strata 공식 install script로 최신 Strata release를 `strata-home/`에 설치합니다 |
| `prepare` | Strata가 Metal engine을 받고, model을 engine format으로 준비합니다 (약 27GB) |
| `merge` | 한국어 LoRA를 model의 output head에 merge합니다 |
| `pack` | Merge한 model로 Strata pack을 만듭니다 |
| `mtp` | 그 Strata release가 쓰는 MTP draft layer(375MB)를 받아 변환합니다 |
| `config` | `strata/settings.json`대로 serving config를 씁니다 |
| `cleanup` | Merge에만 쓰인 중간 결과물 두 개를 지웁니다 |

```bash
./strata/launch.sh
```

설치는 **최신 Strata release**를 받고 `strata-home/release.json`에 기록합니다. Installer를 다시 실행해도 그 release를 그대로 씁니다. `./strata/install.sh --pinned`는 대신 마지막으로 검증된 version(Strata v0.2.28)을 설치하며, 더 새 release가 이 구성에서 동작하지 않을 때의 대안입니다.

Model loading에 약 1분이 걸리고, web UI 주소와 ARTEX용 Base URL이 출력되면 준비된 것입니다. Browser에서 <http://127.0.0.1:18086/>을 엽니다. 종료는 Ctrl+C 또는 `./strata/stop.sh`입니다. 이 구성은 `127.0.0.1`에만 열립니다.

LoRA를 merge하는 이유는 Strata의 Metal engine에 LoRA adapter를 runtime에 붙이는 option이 없기 때문입니다. 원본 model 파일은 수정하지 않고, 복제본의 tensor 하나(output head)만 바꿉니다. Step별 설명은 [docs/strata.ko.md](docs/strata.ko.md)에 있습니다.

## 설치가 됐는지 확인하기

```bash
./strata/install.sh --check
```

아무것도 바꾸지 않고 step별 상태만 보여 줍니다(Strata 구성). Server를 켠 뒤에는 아래로 응답을 확인합니다. llama.cpp 구성이면 port를 `18082`, model name을 `qwen4-heretic-tyne-kor`로 바꿉니다.

```bash
curl -s http://127.0.0.1:18086/health
```

```bash
curl -s http://127.0.0.1:18086/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"qwen4-35b-a3b-tyne-kor-multilingual","messages":[{"role":"user","content":"안녕하세요. 한 문장으로 자기소개해 주세요."}],"max_tokens":200}'
```

## 도구 연결하기

먼저 model을 실행합니다(`./launch.sh` 또는 `./strata/launch.sh`). Login이나 API key 확인이 없으므로, key를 꼭 요구하는 client에는 아무 placeholder나 넣으면 됩니다. Strata 구성의 주소는 이 Mac 안에서만 열리고, llama.cpp 구성의 port는 기본값이 모든 interface입니다(A 항목의 안내 참고).

| Client | llama.cpp | Strata | API |
|---|---|---|---|
| Web chat 화면 | <http://127.0.0.1:18082/> | <http://127.0.0.1:18086/> | — |
| ARTEX | `http://127.0.0.1:18082/v1` | `http://127.0.0.1:18091/v1` | OpenAI Responses (`/v1/responses`) |
| Codex CLI | 구성하지 않음 | `http://127.0.0.1:18090/v1` | OpenAI Responses (`/v1/responses`) |
| 그 밖의 OpenAI 호환 client | `http://127.0.0.1:18082/v1` | `http://127.0.0.1:18086/v1` | Chat Completions 또는 Responses |
| Model name | `qwen4-heretic-tyne-kor` | `qwen4-35b-a3b-tyne-kor-multilingual` | |

Strata 구성에서는 `./strata/launch.sh`가 model server와 bridge 둘을 함께 띄우고, `./strata/stop.sh`가 셋을 함께 내립니다.

### ARTEX

ARTEX의 LLM profile에 아래 값을 넣습니다. 이 repository가 ARTEX 설정을 대신 바꾸지는 않습니다.

| 설정 | llama.cpp | Strata |
|---|---|---|
| API format | openai-responses | openai-responses |
| Base URL | `http://127.0.0.1:18082/v1` | `http://127.0.0.1:18091/v1` |
| Model | `qwen4-heretic-tyne-kor` | `qwen4-35b-a3b-tyne-kor-multilingual` |
| API key | `local-no-key` 같은 placeholder | 같음 |
| Context window | 64K 이하 | 64K 이하 |
| Thinking / reasoning effort | enabled / low | enabled / low |

Profile에 `high`를 넣어도 bridge가 `low`로 낮춰 전달합니다. 측정에서 `low`는 `high`와 정답률이 비슷하면서 시간이 절반이었고, reasoning을 끄면 code analysis 정답률이 크게 떨어졌습니다.

Bridge가 바꾸는 것: `add_intent`, `set_goals`, `set_constraints`, `add_task_scope`의 비어 있는 array item schema를 채우고, `record_fact`에는 정해진 facts array를 줍니다. 그래서 model이 쓰는 tool argument가 ARTEX가 받는 형태로 나옵니다. 자세한 내용은 [docs/artex-integration.ko.md](docs/artex-integration.ko.md)에 있습니다.

### Codex CLI

Codex는 Strata 구성에서 씁니다. Profile을 한 번 설치하고, 이후에는 어느 directory에서든 그 profile로 Codex를 시작합니다.

```bash
./strata/codex.sh --install-profile
```

```bash
codex -p strata
```

첫 명령은 `~/.codex/strata.config.toml`을 씁니다. 별도 profile 파일이고 기존 Codex 설정 위에 겹쳐 적용되므로, 기존에 정한 approval policy, sandbox mode, MCP server, plugin은 그대로 적용됩니다. 내용은 다음과 같습니다.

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

- **Bridge가 필요한 이유.** MCP와 plugin tool을 처음부터 전부 선언하면 request가 64K context보다 훨씬 커지므로, `models.json`으로 Codex의 tool search를 켭니다. 그러면 Codex는 찾은 tool을 대화 기록에 `tool_search_output` 항목으로 넣는데, 이것은 OpenAI server만 읽습니다. Bridge가 그것을 request의 `tools` 목록으로 옮겨 줍니다.
- **되는 것.** 파일 읽기와 수정, shell 명령, shell에서의 network 접근, tool search로 찾은 MCP tool, plugin skill, 자동 compaction을 각각 local model로 돌려 확인했습니다.
- **안 되는 것.** Codex 내장 web search와 image 입력은 OpenAI가 제공하는 기능이라 꺼져 있습니다. 계정 연결 도구(apps)는 일부러 꺼 두었습니다. 새 session은 먼저 prompt 약 15K token을 읽어서 20~70초가 걸립니다.

제한 사항과 시험한 범위는 [docs/strata.ko.md](docs/strata.ko.md#codex-cli-연결-선택)에 있습니다.

## 설정 바꾸기

**llama.cpp**: 기본값은 [config/default.env](config/default.env)입니다. 바꿀 값만 `config/local.env`에 적거나 실행할 때 environment variable로 줍니다. 우선순위는 environment variable > `local.env` > `default.env`입니다.

```bash
cp config/local.env.example config/local.env
```

```bash
QWEN4_SLOTS=1 ./launch.sh
```

**Strata**: 기본값은 [strata/settings.json](strata/settings.json)입니다. 바꿀 값만 `config/strata.local.json`에 적고, serving config를 다시 쓴 뒤 server를 재시작합니다.

```bash
cp config/strata.local.json.example config/strata.local.json
```

```bash
./strata/install.sh --step config
```

| 자주 바꾸는 것 | llama.cpp | Strata |
|---|---|---|
| 동시 request 수 (slot) | `QWEN4_SLOTS` | `slots` |
| Slot당 context | `QWEN4_CONTEXT` | `context` |
| MTP on/off | `QWEN4_SPEC_MODE` (`mtp` / `none`) | `mtp` (`true` / `false`) |
| 기본 reasoning effort | `QWEN4_REASONING_EFFORT` | `reasoning_effort` |
| Reasoning effort 상한 (cap) | `QWEN4_REASONING_EFFORT_CAP` | `reasoning_effort_cap` |

혼자 web UI에서만 쓸 때는 slot 1개가 request 하나당 20~30% 빠릅니다. ARTEX처럼 request가 겹칠 때는 2개가 전체 throughput이 많습니다. 모든 key의 의미는 [docs/configuration.ko.md](docs/configuration.ko.md)(llama.cpp)와 [docs/strata.ko.md](docs/strata.ko.md)(Strata)에 있습니다.

Model 파일을 이미 받아 두었다면 `config/local.env`에 `QWEN4_MODELS_DIR=/absolute/path/to/models`를 적으면 두 구성 모두 그 폴더를 씁니다.

## Troubleshooting

| 증상 | 원인과 해결 |
|---|---|
| `Python 3.14+ is required` | Python이 낮습니다. 3.14 이상을 설치하거나 `QWEN4_PYTHON`으로 경로를 지정합니다 |
| 설치가 중간에 멈춤, network error | 같은 install 명령을 다시 실행합니다. Download는 이어 받습니다 |
| `Size/SHA256 mismatch` | 받은 파일이 고정값과 다릅니다. Message에 나온 `.partial` 파일을 지우고 다시 실행합니다 |
| `... needs about 32 GiB free` | Strata prepare step에 disk가 부족합니다. 공간을 확보한 뒤 다시 실행합니다 |
| `Port 18082 is in use` / `Strata is running on port 18086` | 다른 구성이 켜져 있습니다. 그쪽을 먼저 종료합니다 (`./stop.sh` 또는 `./strata/stop.sh`) |
| 최신 Strata release가 어느 step에서 실패함 | 새 폴더에 마지막으로 검증된 version을 설치합니다: `QWEN4_STRATA_HOME=/new/path ./strata/install.sh --pinned`. [docs/strata.ko.md](docs/strata.ko.md)를 봅니다 |
| 켠 직후 ARTEX connection test가 timeout | Model을 loading하는 중입니다. Loading이 끝난 뒤 다시 검사합니다 |
| 가끔 몇 초씩 멈칫함, 첫 request가 느림 | Memory 부족입니다. Browser, virtual machine 등 memory를 많이 쓰는 app을 닫습니다 |
| Strata 설치 폴더를 옮기고 싶음 | Config에 absolute path가 들어가므로 옮기지 말고, `QWEN4_STRATA_HOME`을 새 위치로 지정해 다시 설치합니다 (model 파일은 재사용) |

## Repository 구성

```text
scripts/      llama.cpp 구성 install (install.sh), model download·검증
launch.sh     llama.cpp 구성 launch,  stop.sh 종료
strata/       Strata 구성 install·launch·stop, settings (settings.json)
strata/codex/ Codex profile, model catalog, tool bridge
compat/       두 구성이 함께 쓰는 ARTEX bridge (compatibility proxy)
config/       기본 설정과 개인 설정 예시
manifests/    받을 파일과 만들어질 파일의 고정 revision·SHA-256
bench/        Benchmark: speed, cache, reasoning effort. 그래프 data와 docs/img/를 그리는 script
docs/         상세 문서
tests/        Model 없이 도는 test
AGENTS.md     설치·실행·연결을 맡은 AI agent가 읽는 안내
```

설치하면 생기는 `models/`, `bin/`, `downloads/`, `logs/`, `results/`, `strata-home/`은 commit되지 않습니다. Model weight, binary, log, 대화, 인증 정보는 repository에 포함하지 않습니다.

## 더 읽을 것

- [Strata 구성: install step, settings, 검증 범위](docs/strata.ko.md)
- [llama.cpp 구성: settings와 동작](docs/configuration.ko.md)
- [ARTEX 연결과 tool 호환](docs/artex-integration.ko.md)
- [Codex CLI 연결, 제한 사항, 시험한 범위](docs/strata.ko.md#codex-cli-연결-선택)
- [Benchmark 결과](docs/benchmarks.ko.md)
- [고정 artifact와 출처](docs/artifacts.ko.md)
- [Third-party notice: Codex 기본 prompt의 출처와 license](NOTICE.md)

## Test와 검증 범위

```bash
python3 -m unittest discover -s tests
```

Model, ARTEX, 인증 없이 실행됩니다. `tests/fixtures/coding`은 실패를 재현하기 위한 예제 code라서 그 폴더의 test는 일부러 실패합니다.

- llama.cpp 구성은 실제로 운영하던 설정을 옮긴 것입니다. Engine archive의 download·검증·실행은 새 clone에서 확인했고, model 전체를 다시 받아 띄우는 것까지는 다시 해 보지 않았습니다.
- Strata 구성은 install script를 빈 폴더에 실제로 실행해 확인했습니다. 2026-12-09에 최신 release(Strata v0.2.29)로 원본 shard부터 끝까지 돌려, 만들어진 prepared 파일(22GB), merged model(23GB), pack, serving config가 운영 중인 설치와 일치했습니다. 이어서 그 폴더에서 `strata/launch.sh`로 최신 release를 띄웠습니다. Model이 load됐고, 기능 검사가 통과했으며, 속도는 설치된 version과 같았습니다([benchmark](docs/benchmarks.ko.md)). 최신 release에서 ARTEX 작업 전체를 돌려 보지는 않았습니다. 자세한 범위는 [docs/strata.ko.md](docs/strata.ko.md#검증한-범위와-하지-못한-것)에 있습니다.
