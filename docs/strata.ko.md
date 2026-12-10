# Strata로 실행하기

[English](strata.md) | **한국어**

같은 Tyne-kor Qwen4 Q4_K_M model을 [Strata](https://github.com/Niko1221/Strata)의 Metal engine으로 실행하는 구성입니다. 한국어 LoRA는 output head에 merge해 두고, Strata 공식 MTP draft layer를 붙입니다. llama.cpp 구성과 같은 repository·같은 model 폴더를 쓰지만 **두 server를 동시에 띄우지는 않습니다**(RAM 36GB에 model 둘이 들어가지 않음).

```text
web → 127.0.0.1:18086 Strata server → Metal GPU
ARTEX → 127.0.0.1:18091 compatibility bridge(compat/proxy.py) → 18086
Codex → 127.0.0.1:18090 tool bridge(strata/codex) → 18086
```

## 설치

```bash
git clone https://github.com/blackmoon321/qwen4-35b-macos.git
cd qwen4-35b-macos
./strata/install.sh
./strata/launch.sh
```

필요 환경은 llama.cpp 구성과 같습니다(최소 사양 Apple M3 이상, RAM 36GB 이상, Python 3.14+). 여유 disk는 model download 35GB에 더해 **Strata 준비 파일 약 27GB + 여유 5GB**가 필요합니다. Merged model은 APFS clone으로 만들어 추가로 0.5GB만 씁니다.

`install.sh`는 아래 9단계를 순서대로 실행합니다. 각 단계는 결과물을 먼저 확인하고 이미 끝났으면 건너뛰므로, 중간에 멈췄다면 같은 명령을 다시 실행하면 이어서 진행합니다.

| 단계 | 하는 일 | 검증 |
|---|---|---|
| `models` | Tyne GGUF 2조각과 LoRA download | 고정 revision, 크기, SHA-256 |
| `llama-tools` | llama.cpp b12987 archive 설치 (merge tool `llama-export-lora`, `llama-quantize` 사용) | archive·binary SHA-256 |
| `terminal` | Strata 공식 `install.sh`로 Strata Terminal 설치. 최신 release에서 받음 (`--pinned`면 고정된 release) | Install script SHA-256을 release와 대조, Strata 자체 checksum·서명 검사 |
| `prepare` | Strata `setup.py`로 그 release의 Metal engine을 받고 model을 engine 형식(`trunk40.gguf`, pack)으로 준비 | Strata 자체 package 검사, trunk·expert profile hash를 검증된 build와 비교 |
| `merge` | output head만 떼어 LoRA를 merge(F16) → Q8_0 변환 → trunk 복제본의 output head byte만 교체 | merge 전·F16·Q8 output head SHA-256, 표본 수치 검사 |
| `pack` | merged trunk로 Strata pack 재생성 | pack 파일 9개 SHA-256 |
| `mtp` | 설치된 Strata가 지정한 draft layer(`Qwen4-35B-A3B-MTP.strata`, 375MB)를 받아 Metal engine용으로 변환 | 설치된 Strata가 지정한 크기와 SHA-256 (`--pinned`면 manifest 값) |
| `config` | `strata/settings.json`대로 serving config 작성 | 기대 설정과 일치 |
| `cleanup` | Merge만 읽는 것 삭제: prepared `trunk40.gguf`와 LoRA를 합치기 전 model의 pack | `merge`와 `pack`이 검증된 뒤에만 실행 |

Server가 읽는 것은 merged trunk, merged pack, 원본 두 번째 shard, draft layer입니다. Prepared trunk와 merged trunk는 APFS clone 한 쌍이라, `cleanup` 전에는 폴더에 23GB 파일이 두 개로 보이지만 디스크에서는 0.5GB만 빼고 같은 block을 씁니다. Prepared 쪽을 지우면 그 pack까지 합쳐 약 1.3GB가 비워지고, server가 쓰는 것마다 파일이 하나씩만 남습니다. 다시 merge하려면(예: 다른 LoRA) merged trunk를 다른 곳으로 옮기고 `install.sh`를 실행합니다. `prepare`가 원본 shard에서 trunk를 다시 만듭니다.

```bash
./strata/install.sh --check              # 각 단계 상태만 보고, 아무것도 바꾸지 않음
./strata/install.sh --step config        # 한 단계만 실행
./strata/install.sh --check --full-hash  # 23GB trunk까지 SHA-256 대조 (약 2분)
```

검증된 build의 hash는 [manifests/strata.json](../manifests/strata.json)에 있습니다. `--pinned`에서는 만들어진 파일의 hash가 이와 다르면 설치를 멈춥니다(`--allow-hash-mismatch`로 계속 가능). 최신 release에서는 차이를 알려 주고 계속 진행합니다. 두 경우 모두 merge 수치 검사는 통과해야 합니다.

### 어떤 Strata version이 설치되나

새로 설치하면 **Strata의 최신 release**를 받습니다. Installer가 최신 release를 찾아, 그 release 자체의 파일(`SHA256SUMS.txt`, `install-manifest.txt`, `strata-feed.json`)에서 Mac용 Terminal과 Metal engine version을 읽고, Strata install script를 release의 checksum과 대조한 뒤, 설치한 내용을 `strata-home/release.json`에 기록합니다. Draft layer 파일은 설치된 Strata가 스스로 지정한 것을 받으므로, 새 Strata에는 그 release에 맞는 draft layer가 따라옵니다.

같은 홈에서 다시 실행하면 기록된 release를 계속 씁니다. 저절로 더 새 version으로 넘어가지 않습니다. 모든 Strata tool에 그 release의 feed를 넘기므로(`STRATA_UPDATE_FEED`), Terminal·engine·tool이 한 release로 맞춰집니다. 이미 설치된 것을 더 새 Strata로 옮기려면 새 폴더에 설치해(`QWEN4_STRATA_HOME=/new/path ./strata/install.sh`) 비교한 뒤 바꿉니다. 설치된 홈 안에서 `strata update`를 실행하지 마세요.

```bash
./strata/install.sh            # 최신 Strata release
./strata/install.sh --pinned   # manifests/strata.json에 고정된 version (release v0.2.28, Control 0.1.75.2, engine 0.1.75.1)
```

`--pinned`는 `manifests/strata.json`의 hash를 기록할 때 쓴 바로 그 version을 설치하고, 만들어진 파일이 그 hash와 다르면 멈춥니다. 최신 release에는 대조할 기준이 없으므로, 만들어진 파일을 그 hash와 비교해 결과를 알려 주기만 하고 merge의 수치 검사로 판정합니다. 최신 release가 이 구성에서 동작하지 않으면, 새 폴더에 `--pinned`로 설치해 마지막으로 검증된 조합을 쓸 수 있습니다.

### 기존 model 파일 재사용

GGUF를 이미 받아 두었다면 `config/local.env`에 `QWEN4_MODELS_DIR=/absolute/path/to/models`를 적습니다. Strata 설치 위치는 기본이 repository 안의 `strata-home/`(Git 제외)이고 `QWEN4_STRATA_HOME`으로 바꿀 수 있습니다. 설치는 이 두 폴더 밖에 쓰지 않습니다(`~/.local`, 전역 Python package 변경 없음).

기본값에서는 repository 폴더 밖에 아무것도 두지 않습니다. Model은 `models/`, Strata는 `strata-home/`에 있습니다. 나중에 models 폴더를 옮기거나 `QWEN4_MODELS_DIR`를 더 이상 쓰지 않게 되면, server를 내리고 파일을 옮긴 뒤 `./strata/install.sh --step config`를 실행하고 다시 띄웁니다. Serving config는 지금 쓰는 폴더에서 model 경로를 가져옵니다.

## 설정

기본값은 [strata/settings.json](../strata/settings.json)입니다. 바꿀 값만 `config/strata.local.json`에 적으면 덮어씁니다(예시: [config/strata.local.json.example](../config/strata.local.json.example)). 바꾼 뒤에는 설정을 다시 쓰고 server를 재시작합니다.

```bash
./strata/install.sh --step config
./strata/stop.sh && ./strata/launch.sh
```

| 키 | 기본 | 의미 |
|---|---|---|
| `slots` | 2 | 동시에 생성하는 request 수 (engine `--batch`). Slot당 약 0.85GB |
| `mtp` | true | MTP draft layer 사용 (`--spec 3 --mtp <rt>`) |
| `context` | 65536 | slot당 context |
| `reasoning_effort` | low | request가 강도를 지정하지 않았을 때의 기본값 |
| `reasoning_effort_cap` | low | ARTEX bridge가 request 강도에 거는 cap. `none`은 cap 없음, `off`는 모든 request의 reasoning을 끔 |
| `conversation_cache_min_free_mib` | 512 | conversation cache를 보관할 때 남겨 둘 RAM. Engine 기본값은 2560 |
| `vram_reserve_mib` | 512 | engine이 비워 두는 GPU memory |
| `codex_port` | 18090 | Codex tool bridge의 port |
| `undeclared_tool_calls` | call | Request가 선언하지 않은 tool 이름으로 형식이 맞는 호출이 나왔을 때 server가 하는 일. `call`은 client에 호출로 넘기고, `text`(Strata 자체 기본값)는 글자로 돌려줍니다. 아래 참고 |

다른 profile을 잠깐 쓰려면 파일을 따로 두고 `QWEN4_STRATA_SETTINGS=/path/to/one-slot.json ./strata/install.sh --step config`처럼 지정합니다.

### 이 값들을 고른 이유 (M3 계열 Mac, RAM 36GB, 2026-12-08 측정)

- **`conversation_cache_min_free_mib` 512.** 가용 RAM이 2GiB 안팎인 상태에서 기본값 2560으로는 매 request가 `skip parking`으로 끝나 cache가 전혀 보관되지 않았습니다. 두 대화가 번갈아 들어오면 prompt를 매번 처음부터 읽었습니다. 512로 낮춘 뒤 실제 ARTEX 사용에서 prompt 재사용이 38%에서 81%로 올랐습니다.
- **`slots` 2.** ARTEX는 생성 시간의 약 80% 동안 request 두 개를 겹쳐 보냈습니다. 두 request를 동시에 보내면 전체 완료가 18.8초에서 15.6~15.9초로 줄었습니다. 대신 혼자 보낸 request는 20~30% 느려지고, 두 slot이 같이 돌 때는 MTP draft가 꺼집니다. Web에서 혼자 쓸 때는 1이 빠릅니다.
- **`mtp` true.** slot 1개 기준 generation 속도가 한국어 41→47, code 45→59, 영어 45→50 tok/s로 올랐습니다. 긴 prompt 읽기는 10~20% 느려졌습니다.
- **`reasoning_effort` low.** code 분석 평가에서 low 87/88, high 85/88, reasoning off 65/88이었고 평균 시간은 19초 / 34초 / 7초였습니다.

숫자의 조건과 한계는 [benchmarks.ko.md](benchmarks.ko.md)에 있습니다.

### 설정에서 틀리기 쉬운 점

`render_config.py`가 처리하지만, 설정 파일을 손으로 고칠 때는 알아야 합니다.

- `"drafting": "off"` 또는 `"mtp": false`이면 server가 engine argument에서 `--mtp`를 뺍니다. MTP를 켜려면 둘 다 `"mtp"`/`true`여야 합니다.
- 설정 key `qwen4_mtp`는 이 model 이름(직접 지정한 이름)에서는 무시됩니다. `--mtp <rt>`를 `args`에 직접 넣어야 합니다.
- llama.cpp용 Tyne MTP GGUF(Q8_0)는 Metal engine에서 쓸 수 없습니다. Strata의 `.strata` draft layer를 변환해야 합니다.
- 변환된 `mtp-q2_0.gguf`는 원본 `.strata`를 절대 경로로 참조합니다. `mtp-source/`의 원본을 지우거나 옮기면 안 됩니다.
- Strata가 쓴 설정에도 절대 경로가 들어갑니다. Strata 홈 폴더를 옮기는 것은 지원하지 않으며, `QWEN4_STRATA_HOME`을 새 위치로 지정해 다시 설치합니다(model 파일은 재사용).

## 실행과 종료

```bash
./strata/launch.sh        # server와 bridge 2개를 함께 시작. model loading 약 1분. Ctrl+C로 종료
./strata/stop.sh          # 다른 terminal에서 종료 request
./strata/strata.sh models # Strata 자체 CLI를 이 설치에 대해 실행
```

`launch.sh`는 llama.cpp 구성의 port(18082, 18084)가 사용 중이면 시작하지 않습니다. 이미 Strata가 18086에서 돌고 있으면 주소만 표시하고 끝냅니다. 어느 경우에도 다른 process를 종료하지 않습니다.

Log는 Strata 홈의 `logs/`에 있습니다. `strata-engine.log`에는 request마다 prompt 재사용량과 generation 속도가 남습니다.

```text
strata serve: prompt 14964 tokens = 12986 reused + 1978 read in 3239 ms (610.7 tok/s), 120 generated in 2442 ms (49.1 tok/s), drafts accepted 63 of 112
```

시작 직후 `MTP draft layer from ...mtp-q2_0.gguf`와 `2 batch slots` 줄이 보이면 MTP와 slot이 적용된 것입니다.

## ARTEX 연결

| 설정 | 값 |
|---|---|
| API 형식 | openai-responses, streaming |
| Base URL | http://127.0.0.1:18091/v1 |
| Model | qwen4-35b-a3b-tyne-kor-multilingual |
| Context | 64K |
| thinking / effort | enabled / low |

Bridge는 llama.cpp 구성과 같은 `compat/proxy.py`입니다(tool schema 보완, reasoning effort cap). Model을 따로 올리지 않습니다. ARTEX profile은 ARTEX에서 직접 바꿉니다. 이 repository는 ARTEX를 수정하지 않습니다.

## Codex CLI 연결 (선택)

Codex를 local model로 시작하는 방법은 두 가지이고, 둘 다 같은 설정(`strata/codex/launch.py`)을 씁니다.

```bash
./strata/codex.sh --install-profile    # 한 번만: ~/.codex/strata.config.toml을 씁니다
codex -p strata                        # 이후에는 어느 directory에서든
```

```bash
/path/to/qwen4-35b-macos/strata/codex.sh    # profile 없이: 실행할 때만 설정을 넘깁니다
```

Codex는 모르는 model 이름에 대해 tool 검색을 끄고 모든 tool을 한 번에 보내는데, 그러면 입력이 약 21만 token이 되어 64K를 넘습니다. `strata/codex/models.json`으로 tool 검색을 켜고, `tool_proxy.py`가 검색으로 찾은 tool만 request의 tool 목록에 추가합니다. `launch.sh`가 이 tool bridge를 `codex_port`(18090)에 server와 함께 켜므로, server가 켜져 있으면 profile이 바로 동작합니다.

`~/.codex/config.toml`은 수정하지 않습니다. Profile은 별도 파일이고 기본 Codex config 위에 겹쳐 적용되므로, 거기에 설정한 approval policy, sandbox mode, MCP server, plugin은 그대로 적용됩니다. `context`, `reasoning_effort`, `codex_port`를 바꾸거나 repository 폴더를 옮긴 뒤에는 `--install-profile`을 다시 실행합니다. 이 repository가 쓰지 않은 `strata.config.toml`은 건드리지 않습니다.

App(Notion, Google Drive 같은 계정 연결 도구)은 local model에서 꺼 둡니다: `features.apps = false`. 시험에서 model이 가끔 관계없는 tool을 `placeholder`라는 의미 없는 값으로 호출했고(9번 중 3번), app이 켜져 있을 때 그중 두 번은 연결된 계정으로 나갔습니다. MCP server와 plugin skill은 그대로 쓸 수 있고 tool 검색으로 찾습니다.

Local model에서 각각 새 session으로 돌려 본 것: 파일 읽기와 수정, 여러 파일 생성과 수정, shell과 network 접근, tool 검색으로 찾은 MCP tool 호출(`filesystem`, `node_repl`), plugin skill을 끝까지 사용(spreadsheets skill로 `.xlsx` 생성), 자동 압축(47K token에서 일어났고 이후 기억한 18개 항목이 모두 맞음), read-only sandbox의 쓰기 차단. 안 되거나 불안정한 것: 기본 web search와 image 입력은 쓸 수 없고, 이 구성에서 Codex는 plan tool을 주지 않으며, sub-agent 생성은 한 번은 됐고 한 번은 model이 tool 이름을 틀리게 써서 호출문이 답변 글로 남은 채 끝났습니다.

**틀린 tool 이름으로 쓴 호출.** Model이 가끔 없는 tool 이름을 씁니다(확인된 예: 압축 직후 `exec_command` 대신 `exec`, request 113번 중 2번). `undeclared_tool_calls`가 `text`이면 Strata는 그 호출을 model이 쓴 글자 그대로 돌려주고, client는 답변이 끝난 것으로 읽어서 화면에 `<tool_call>`이 찍힌 채 아무것도 실행하지 않고 turn이 끝납니다. `call`이면 client가 model이 쓴 이름 그대로 호출을 받고(이름을 추측하지 않음), 자기 방식의 unknown-tool 오류로 답한 뒤 turn을 이어 갑니다. 2026-12-09에 확인한 것: Strata의 parser는 멈춘 session의 실제 문구를 `call` mode에서 호출로 바꿉니다. Codex는 아무것도 실행하지 않고 `unsupported call: exec`로 답한 뒤 계속합니다. ARTEX의 agent loop는 `Error: unknown tool "exec"`로 답합니다(코드로 확인, 실행하지는 않음). 그리고 두 오류 중 어느 것을 받아도 model은 실제 server에서 8번 중 8번 `exec_command`로 다시 호출했습니다. 확인하지 못한 것: 실제 Codex나 ARTEX session에서 이런 실수가 저절로 나는 경우(model이 시켜도 이름을 틀리게 쓰지 않아서 재현하지 못함). 호출문 형식 자체가 깨진 경우(닫지 않은 tag)는 어느 mode에서도 글자로 돌아갑니다. 이 repository의 기본값은 `call`입니다. Strata 자체 기본값으로 되돌리려면 `config/strata.local.json`에 `{"undeclared_tool_calls": "text"}`를 넣고 `./strata/install.sh --step config`를 실행한 뒤 재시작합니다.

Codex CLI 0.174.0에서 2026-12-09에 확인했습니다. Profile로 Codex가 파일을 읽고 답했고, 파일을 고친 뒤 실행해서 검증했습니다. Session의 첫 request는 약 15.6K token(기본 prompt와 tool 정의)이고 읽는 데 20~70초가 걸렸습니다. 같은 session의 이후 request는 이를 재사용해 약 1초 만에 읽었습니다. Generation은 37~55 tok/s였습니다.

## 측정 script

Server가 켜진 상태에서 실행합니다. 결과는 `results/`(Git 제외)에 저장됩니다.

```bash
python3 bench/bench_mtp.py <label>          # 고정 prompt 3개의 generation 속도
python3 bench/bench_cache.py <label>        # 두 대화가 번갈아 들어올 때 prompt 재사용
python3 bench/bench_concurrent.py <label>   # request 2개를 동시에 보냈을 때
python3 bench/eval_effort.py <label>        # reasoning effort low/high/끔의 정답률과 시간 (약 10~15분)
```

## 검증한 범위와 하지 못한 것

이 repository의 `install.sh`를 빈 폴더에 실제로 두 번 실행했습니다.

- **2026-12-09, 최신 release (Strata v0.2.29: Control 0.1.77, Metal engine 0.1.77).** 원본 shard에서 22GB trunk를 새로 만드는 것까지 모든 step을 처음부터 실행했습니다. Model 파일을 이미 받아 둔 상태에서 전체 설치에 약 2분 20초가 걸렸습니다. 준비된 trunk, merged trunk(23GB), pack 파일 9개, expert profile의 SHA-256이 manifest에 기록된 hash와 같습니다. Serving config는 실사용 중인 설치와 log 경로만 다르고, server가 engine에 넘기는 argument도 같습니다. Draft layer는 이 Strata가 지정한 새 파일(SHA-256 `33251c4b…`)이며, 실사용 중인 설치의 예전 파일(`a88c15d2…`)과 다릅니다.
- **2026-12-08, 고정 version (Strata v0.2.28: Control 0.1.75.2, engine 0.1.75.1).** `terminal`, `merge`, `pack`, `mtp`, `config` step을 처음부터 실행해 실사용 중인 설치와 일치했습니다. `prepare` step은 이미 있던 trunk를 재사용했습니다.
- 준비된 trunk는 서로 다른 두 Strata version으로 따로 만든 결과가 byte 단위로 같았습니다. 따라서 manifest의 hash는 두 version 모두에 유효합니다.

- **2026-12-09, 최신 release로 model을 띄워 request를 처리했습니다.** 실사용 server를 내리고, 최신 release를 빈 폴더에 설치해 `strata/launch.sh`로 띄우고(model loading 68초, MTP와 2 slot 적용, ARTEX bridge 연결) 측정한 뒤 `strata/stop.sh`로 내렸습니다. 한국어, JSON, tool 호출, Responses API 검사가 통과했고, conversation cache가 prompt를 재사용했으며, generation 속도는 설치된 version과 편차 범위 안에서 같고 draft 적중은 조금 더 많았습니다. 숫자는 [benchmarks.ko.md](benchmarks.ko.md)에 있습니다.

확인하지 못한 것:

- 고정 version(`--pinned`)은 새로 설치한 폴더에서 띄워 보지 않았습니다. 지금까지 실사용해 온 설치와 같은 version입니다.
- 최신 release에서 ARTEX 작업 전체를 돌려 보지는 않았습니다.
- 처음부터 끝까지의 download(model 35GB)는 다시 받지 않았습니다. Download code는 llama.cpp 구성과 같은 것을 씁니다.

## 출처

- Strata release: <https://github.com/Niko1221/Strata/releases/tag/v0.2.28>
- Draft layer: <https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata>
- LoRA를 실행 시 붙이는 option이 Metal engine에 없어 merge한 배경: <https://github.com/Niko1221/Strata/issues/8232>
- Merge tool: <https://github.com/ggml-org/llama.cpp/blob/b12987/tools/export-lora/export-lora.cpp>
