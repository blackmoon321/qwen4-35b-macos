# 현재 설정과 적용 위치 (llama.cpp 구성)

[English](configuration.md) | **한국어**

Strata 구성의 설정은 [strata.ko.md](strata.ko.md)에 있습니다. 이 문서는 llama.cpp 구성을 설명합니다.

2026-12-08 KST 기준 실행 중인 구성의 기본값을 기록합니다. Repository는 별도 checkout이며 기존 server는 기존 LocalLLM 폴더에서 계속 실행 중입니다.

## Model과 reasoning

| 항목 | 값 | 의미 |
|---|---|---|
| Model | Tyne-kor/Qwen4-35B-A3B-Heretic-GGUF | t78 Q4_K_M, 두 GGUF 조각 |
| Model weight | Q4_K_M | KV cache quantization과 별개 |
| 한국어 LoRA | LPFchan Multilingual-Fix | 실행 시 별도 adapter 적용; 원본 weight를 덮어쓰지 않음 |
| Engine | llama.cpp b12987, commit ef708d40d | 공식 macOS arm64 artifact |
| 동시 slot | 2 | 동시 LLM request 수이며 사용자/ARTEX 작업 수와 같지 않음 |
| Slot당 context | 65,536 token | 입력·출력·thinking의 전체 context |
| 전체 context | 131,072 token | `-c 131072 -np 2 --no-kv-unified` |
| Batching | continuous batching | request들이 GPU 처리 시간을 공유함 |
| KV K/V | q8_0 / q8_0 | 본 model과 MTP draft 모두 명시 |
| Thinking | on, effort low | reasoning을 끄지 않고 강도 지시를 낮춤 |
| Request effort 정책 | low일 때 low cap | medium/high/xhigh/max request를 low로 변환 |
| MTP | draft-mtp, 최대2 | 별도 model process 없이 내장 MTP 사용 |
| Flash Attention | on | cache 계산 option |
| Microbatch | 256 | `-ub 256` |
| Prompt RAM cache | 2,048MiB | `--cache-ram`; KV 전체량이나 model RAM cap이 아님 |
| GPU offload | `-ngl all` | per-layer token embedding은 CPU로 별도 지정 |
| Model loading | mmap, lazy on | 일부 텐서 행을 필요할 때 파일에서 읽음 |
| 텐서 예외 | `per_layer_token_embd=CPU` | SSD mmap 사용 구성 |
| Sampling | temp1.0 / top_p0.95 / top_k20 / min_p0 / presence_penalty0 | thinking on 기본값; 개별 request가 덮어쓸 수 있음 |

SSD는 일부 weight 접근과 OS 파일 매핑/swap에 사용됩니다. SSD가 RAM과 같은 속도를 내거나 memory 부족을 무제한 해결하는 구조는 아닙니다. 세 번째 LLM request는 빈 slot을 기다리고, 긴 입력 prefill 중 다른 request의 생성도 느려질 수 있습니다.

KV cache는 최초 F16이었습니다. 과거 3×64K F16 동시 생성에서 Metal OutOfMemory가 발생해 본 model·MTP KV를 Q8_0로 변경했고 현재도 유지합니다. Model Q4_K_M 파일 자체는 바꾸지 않았습니다.

## 설정 파일과 우선순위

- `config/default.env`: version 관리되는 공통 기본값.
- `config/local.env`: 개인 경로/설정. Git 제외. 환경변수가 우선함.
- `scripts/common.sh`: 설정 파일 읽기 및 Python 3.14+ 확인. Local 설정을 먼저 채우고 기본값을 보충함.
- `launch-model.sh`: slot당 context×slot 수 계산, model/LoRA/MTP/Metal option을 실제 engine 인수로 구성.
- `compat/run_stack.py`: model·proxy process 관리, network binding과 CORS, effort cap 결정.
- `compat/proxy.py`: tool schema 보완, effort cap 적용, HTTP/SSE 전달.
- `compat/fact_schema.py`: record_fact 필드 및 실제 intent ID 제약.
- `logs/model.log`, `logs/compat-proxy.log`: 새 checkout에서 실행했을 때의 log. 설정 원본이 아님.

`QWEN4_REASONING_EFFORT_CAP=auto`는 server effort가 low일 때 low cap, 그 외에는 cap 없음으로 해석합니다. `none`으로 명시하면 cap을 해제합니다. `off`로 명시하면 request가 어떤 강도를 지정해도 reasoning을 끈 request로 바꿔 전달합니다. thinking off와 `enable_thinking=false`는 cap 함수가 on으로 바꾸지 않습니다. 서로 모순되는 request 설정은 engine이 거부할 수 있습니다.

현재 model 템플릿은 `low/high/xhigh` 및 off를 지원합니다. `medium`을 직접 engine에 보내면 HTTP400입니다. low cap이 켜진 proxy는 medium을 low로 낮춰 전달합니다. low는 사고 token 수를 고정하는 예산이 아니므로 항상 일정 시간 안에 끝난다는 뜻은 아닙니다.

선택 경로: `QWEN4_MODELS_DIR`, `QWEN4_ENGINE`, `QWEN4_PYTHON`. 원시 환경변수나 개인 설정에는 셸 따옴표를 파일 값에 포함하지 않습니다. `QWEN4_DRY_RUN=1 ./launch-model.sh`로 경로/인수를 확인할 수 있습니다.

## Network와 session

- 공개 진입점: `0.0.0.0:18082`, web과 API를 함께 제공.
- 내부 model: `127.0.0.1:18084`. 두 port는 model 두 개를 의미하지 않음.
- API: `/v1/chat/completions`, `/v1/responses`; model alias `qwen4-heretic-tyne-kor`.
- 상태: `/health`, `/slots`, `/__compat/info`.
- 기본 사용자 인증/사용자별 접근 제어 없음. Web 대화는 browser/origin별 local storage에 저장되며 slot은 사용자별 고정 세션이 아님.
- 현재 LAN IP는 환경에 따라 달라지므로 repository에 고정하지 않음. CORS local 인터페이스 목록은 시작 시 구성됨.

## 기존 실행 설치와 repository

기존 실행 설치의 `launch-model.sh`에 같은 기본값이 저장되어 있고 `compat/run_stack.py`가 proxy low cap을 적용합니다. 기존 실행 log 파일명은 `server-32k-high.log`로 남아 있으나 실제 현재 설정은 2×64K/low입니다. 새 checkout은 혼동을 줄이기 위해 `model.log`를 사용합니다.

Repository의 commit/push는 실행 중인 process를 변경하지 않습니다. 새 checkout으로 전환하려면 기존 스택을 그 스택의 종료 명령으로 종료한 후 새 `launch.sh`를 실행합니다. Model 파일은 개인 `QWEN4_MODELS_DIR`로 재사용할 수 있습니다.
