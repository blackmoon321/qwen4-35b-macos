# 측정 결과와 검증 범위

[English](benchmarks.md) | **한국어**

측정일: 2026-12-07 KST. 문서 정리: 2026-12-08 KST. 장비: 최소 사양(Apple M3 이상, RAM 36GB 이상)을 충족하는 M3 계열 Mac, RAM 36GB. 당시 다른 app과 기존 swap이 존재했습니다. 아래 값은 같은 환경의 관측값이며 설정 하나의 독립적인 효과나 다른 Mac에서의 속도를 보장하지 않습니다.

## 현재 기본값: 2×64K / Q8 KV / low

- 실행 인수 및 두 slot의 각각65,536 token, proxy low cap 확인.
- 기존 호환 test 17개 통과.
- high를 명시한 실제 Chat Completions tool 호출이 low로 전달되어 `report_result(value=56)` 정상 완료: 약1.58초.
- high를 명시한 실제 Responses request가 low로 전달되어 `56` 응답 정상 완료: 약1.28초.
- 두 request는 동시에 실행한 간단한 동작 시험이며, 지속 throughput/긴 context/low 정확도 benchmark가 아님.
- 이 구성에서 전체 ARTEX 작업과60K×2 장시간 시험은 아직 수행하지 않음.

## 이전 측정: 3×64K / Q8 KV / high

| 시험 | 결과 |
|---|---|
| 짧은 request 3개, 각각768출력 token | 각27.9~29.1tok/s, 전체28.57초, 합산80.65tok/s |
| 같은 설정에서 단독 짧은 request | 28.06tok/s, 전체28.65초 |
| 입력60,115 token×3, 앞/중간/끝 값 회수 | 총333.80초, 값9/9 정확, 세 응답 stop |
| 긴 입력3개의 첫 token 시간 | 약118 / 228 / 330초 |
| 실제 web A + web B + ARTEX | 약97초 동안 세 request의 slot 점유가 겹침 |
| Web A | 2,050출력 token, 15.02tok/s, 입력 처리 포함144.04초 |
| Web B | 1,466출력 token, 15.67tok/s, 입력 처리 포함100.74초 |
| 실제 ARTEX 코딩 작업 | 249초, test 4개 통과, 실제 intent→fact 연결, 목표 완료 |
| Model process 최대 RSS | 짧은3개24.98GiB / 긴 입력24.99GiB / web+ARTEX24.84GiB |

Generation 속도에는 thinking token이 포함됩니다. 768 token 시험은 throughput을 위한 제한이며 최종 답변 완성도 평가가 아닙니다. 긴 입력 prefill이 다른 request 생성을 지연시켰습니다. RSS는 공유·파일매핑 페이지를 포함하며 GPU 전용 사용량이 아닙니다. web+ARTEX 시험 중 시스템 전체 swap은 약15.1→19.1GiB였고, 다른 앱/기존 swap을 포함합니다.

처음 시도한3×64K/F16은 로드는 됐으나 실제 동시 생성에서 Metal OutOfMemory로 실패했습니다. Q8 KV·Flash Attention on·microbatch256으로 조정 후 위 시험이 완료됐습니다.

## 이전 단일 slot과 thinking 비교

- 1×64K/F16/high의 짧은 단독 request: 52.79tok/s, 전체19.00초. 뒤의3 slot 시험과 cache 형식·microbatch·시스템 상태가 달라 slot 수만의 효과로 해석할 수 없음.
- 이전 high/off code 분석 평가: high87/88(98.9%), off65/88(73.9%), 평균28.0초/8.6초. Tool 과제는 두 모드 모두6/6, 평균17.3초/12.6초.
- 위 high/off 결과를 low 정확도로 대입할 수 없음. low/medium/high 연속 스케일의 효과를 측정한 자료도 아님. medium은 현재 model 템플릿에서 직접 지원하지 않음.

## Repository 패키징 검증

- 외부 작업 기록 없이 실행되는19개 test: 기존 호환17개 + 설정 우선순위/실행 인수 + download 재개/무결성 실패 처리.
- 고정한 공식 engine archive 실제 download·SHA256 확인·압축 해제·version 출력 확인.
- 기존 model 전체를 다시 내려받아 새 server를 띄우는 시험은 실행 중인 설치를 보존하기 위해 수행하지 않음. Download 로직은 작은 local HTTP fixture로 검증함.
- Repository 생성·푸시 과정에서 기존 server 및 ARTEX 소스·profile을 수정하지 않음.

실제 대화·원본 log·ARTEX 작업 기록은 비공개 repository에도 넣지 않고 요약만 보관합니다.

---

# 2026-12-08 측정: Strata와 llama.cpp, Strata 튜닝

같은 장비(M3 계열 Mac, RAM 36GB)에서 다른 app을 켠 채 측정했습니다(시스템 swap 12~22GB 사용 중). 반복 수가 적으므로 몇 % 차이는 우열로 읽지 않습니다. generation 속도에는 thinking token이 포함됩니다.

## Engine 비교 (LoRA 적용, MTP 끔, 1 slot, 64K, low)

<img src="img/bench-engines.svg" width="560" alt="Bar chart. Generation speed on a short input: llama.cpp 47.3, Strata 46.1 tokens per second. Time to the first token of a 10,926-token prompt: llama.cpp 17.5 s, Strata 13.9 s. Start until ready: llama.cpp 10 s, Strata 67 s.">

짧은 입력 79 token 3회, 장문 10,926 token 2회의 중앙값. 출력 384 token 고정, temperature 0, prompt cache 재사용 없음.

| 구성 | 짧은 입력 생성 | 장문 첫 token | 장문 생성 | 시작~준비 |
|---|---|---|---|---|
| Strata, LoRA merged Q8 output head | 46.1 tok/s | 13.9초 | 44.1 tok/s | 67초 |
| llama.cpp, 실행 시 LoRA adapter | 47.3 tok/s | 17.5초 | 45.5 tok/s | 10초 |
| llama.cpp, 같은 merged output head | 48.1 tok/s | 17.3초 | 46.8 tok/s | 12초 |

- Strata는 긴 prompt의 첫 token이 약 20% 빨랐고, generation 속도는 사실상 같았습니다.
- "시작~준비"는 server를 켠 뒤 답할 수 있게 될 때까지의 시간으로, 켤 때 한 번만 듭니다. llama.cpp는 model 파일을 memory에 연결만 하고 필요한 부분을 그때그때 읽습니다(`--load-mode mmap --lazy-mode on`). Strata는 request를 받기 전에 expert cache를 미리 채웁니다(engine log의 시작 6번에서 47~53초).
- llama.cpp 운영 구성(2 slot, LoRA, 내장 MTP)은 짧은 입력 50.6 tok/s, 장문 첫 token 19.0초, 장문 생성 53.3 tok/s였습니다.
- Memory: Strata는 phys_footprint 피크 25~28GiB이고 loading 중 시스템 swap이 13.9→22.8GiB까지 올랐습니다. llama.cpp는 model 약 22GB가 파일 매핑(clean)으로 잡혀 swap 변화가 거의 없었습니다. 두 숫자는 계상 방식이 달라 직접 비교할 수 없지만, 다른 app을 많이 띄운 상태에서는 llama.cpp 쪽 부담이 적습니다.
- Merged output head를 쓰는 두 engine의 output head SHA-256은 같습니다(`c12b8ab3…`). JSON 추출, code 수정, tool 호출 3개 검사는 세 구성 모두 통과했습니다.

## Strata MTP (1 slot, prompt 3개 × 500 token, temperature 0)

<img src="img/bench-mtp.svg" width="560" alt="Bar chart. Generation speed in tokens per second with MTP off and on: Korean explanation 41.2 and 47.3, Python code 44.7 and 59.6, English explanation 44.7 and 49.9.">

| Prompt | MTP 끔 | MTP 켬 (2회) |
|---|---|---|
| 한국어 설명 | 41.2 tok/s | 46.7 / 47.8 |
| 파이썬 code | 44.7 | 59.4 / 59.8 |
| 영어 설명 | 44.7 | 48.9 / 50.8 |

긴 prompt 읽기는 약 760~780 tok/s에서 610~710 tok/s로 느려졌습니다. MTP를 켠 뒤에는 장문 첫 token에서 Strata가 llama.cpp보다 빠르다고 말하기 어렵습니다.

## Strata conversation cache (두 대화를 A1→B1→A2→B2→A3로 번갈아 전송)

| | cache 여유 기준 2560 (engine 기본) | 512 |
|---|---|---|
| 이어지는 턴의 prompt 재사용 | 0 token (`skip parking`) | 전부 재사용 |
| 이어지는 턴 소요 | 약 19초 / 12초 | 2.3~2.8초 |

## Strata slot 1개와 2개 (MTP 켬, cache 512)

| | slot 1 | slot 2 |
|---|---|---|
| Request 2개 동시 전송, 둘 다 끝나기까지 | 18.8초 | 15.6~15.9초 |
| 먼저 끝난 request | 10.0초 | 15.6초 |
| 합산 throughput | 53.3 tok/s | 63~64 tok/s |
| 단독 request (한국어 / code / 영어) | 47 / 59 / 50 tok/s | 33~39 / 41~48 / 37~38 tok/s |

두 slot이 같이 생성하는 동안에는 MTP draft가 돌지 않습니다. Slot 2개에서는 engine이 시작할 때 `0 MiB of VRAM free ... requests may stall` 경고를 냅니다(slot 1개일 때 700MiB).

## Strata 실제 ARTEX 사용 log (engine log 집계)

<img src="img/bench-artex-tuning.svg" width="560" alt="Bar chart. Before and after tuning under real ARTEX use: prompt tokens reused 37.8% and 80.9%; long prompts re-read by more than half, of 176: 117 and 21; total prompt-processing time 2,948 s and 1,773 s.">

| | 오전: slot 1, MTP 끔, cache 2560 | 오후: slot 2, MTP 켬, cache 512 |
|---|---|---|
| Request 수 / prompt token 합 | 197 / 345만 | 217 / 345만 |
| Prompt 재사용 | 37.8% | 80.9% |
| 8K 이상 prompt 176개 중 절반 넘게 다시 읽은 것 | 117 | 21 |
| Prompt 처리 시간 합 | 2,948초 | 1,773초 |
| 생성 | 48.1 tok/s | request당 약 31, 둘 합쳐 약 63 tok/s |

- 두 구간이 같은 ARTEX 작업이었는지는 확인하지 못했습니다. Token 합이 비슷한 두 사용 구간의 비교입니다.
- 오후 구간에서 생성 시간의 약 80%는 두 request가 겹친 상태였습니다. Prompt 크기는 중앙값 16K, 최대 41.7K였습니다.
- 오후 구간에는 새로 읽을 token이 1,500개 미만인데 5초 넘게 걸린 request가 25번 있었고, cache를 SSD로 내보내는 데 344초가 들었습니다. 당시 swap은 22.5GB 중 21.8GB였습니다. Memory 여유가 이 구성의 병목입니다.
- Cache를 고친 뒤 slot 1개로 실제 ARTEX 작업을 돌린 기록은 없습니다.

## Reasoning effort low / high / 끔 (Strata, `bench/eval_effort.py`)

<img src="img/bench-reasoning-effort.svg" width="560" alt="Bar chart. Code-analysis checks passed of 88: low 87, high 85, off 65. Mean time per task: low 19.2 s, high 33.9 s, off 7.5 s.">

Code 분석 4과제와 tool 작업 3과제를 강도별 2회씩(총 42회). temperature 0.2, seed 813/814, request당 출력 4096. 정답은 code를 실행해 미리 계산한 값입니다.

| | code 분석 세부 판정 | 완전 정답 | 평균 시간 | 평균 token (reasoning) |
|---|---|---|---|---|
| low | 87/88 | 7/8 | 19.2초 | 848 (598) |
| high | 85/88 | 5/8 | 33.9초 | 1,649 (1,368) |
| 끔 | 65/88 | 2/8 | 7.5초 | 308 (0) |

| | tool 작업 세부 판정 | 평균 시간 | 평균 token |
|---|---|---|---|
| low | 58/58 | 10.9초 | 401 |
| high | 58/58 | 17.0초 | 651 |
| 끔 | 58/58 | 14.7초 | 569 |

- low와 high의 차이(87 대 85)는 과제당 2회라는 표본에서 오차 범위입니다. high가 낫다는 근거도, low가 낫다는 근거도 되지 않습니다. 시간과 token은 low가 약 절반입니다.
- Reasoning을 끄면 값을 단계별로 따라가야 하는 과제에서 크게 틀렸습니다. 전날 llama.cpp에서 잰 끔 65/88, high 87/88과 같은 경향입니다.
- 짧은 code(수십 줄) 과제입니다. 큰 repository나 긴 agent 작업에 그대로 적용되지는 않습니다.

## ARTEX 전체 작업 (작은 local 코딩 과제, test 4개 통과까지)

| 구성 | 소요 |
|---|---|
| llama.cpp 32K high (작업 38, 39) | 264초, 260초 |
| llama.cpp, record_fact 수정 후 (작업 40) | 190초 |
| llama.cpp 3 slot, web request 2개와 동시 (작업 42) | 249초 |
| Strata 1 slot, MTP 끔, cache 기본값 (작업 43) | 290초 |

Strata 기록은 MTP와 cache를 고치기 전입니다. 현재 Strata 설정으로 같은 과제를 다시 돌린 기록은 없으므로, 최종 설정끼리의 ARTEX 작업 시간 비교는 아직 없습니다.

---

# 2026-12-09 측정: 최신 Strata release와 지금 설치된 것

같은 장비, 같은 model 파일, 같은 설정(2 slot, MTP 켬, cache 여유 기준 512, reasoning low)입니다. 설치돼 있던 server(Strata v0.2.28: Control 0.1.75.2, engine 0.1.75.1, 예전 draft layer `a88c15d2…`)를 내리고, 최신 release(v0.2.29: Control 0.1.77, engine 0.1.77, 새 draft layer `33251c4b…`)를 `strata/install.sh`로 빈 폴더에 설치해 `strata/launch.sh`로 띄워 측정한 뒤 `strata/stop.sh`로 내렸습니다. 그다음 원래 server를 다시 띄워 한 번 더 측정했습니다. `bench/bench_mtp.py`: prompt 3개 × 500 token, temperature 0, 한 번에 request 하나.

| Prompt | 설치된 것 (4회) | 최신 (2회) | Draft 적중, 설치된 것 → 최신 |
|---|---|---|---|
| 한국어 설명 | 35.4 / 39.9 / 38.4 / 41.6 tok/s | 42.1 / 40.4 tok/s | 520 중 239 → 500 중 249 |
| 파이썬 code | 49.6 / 50.7 / 49.9 / 52.3 | 53.9 / 51.9 | 414 중 292 → 383 중 309 |
| 영어 설명 | 43.1 / 44.1 / 44.6 / 45.0 | 45.1 / 43.2 | 476 중 261 → 466 중 266 |

- 새 draft layer는 세 prompt 모두에서 draft가 조금 더 많이 적중했습니다. Generation 속도는 실행 간 편차 범위 안입니다. Code에서 약 5% 높고, 영어에서는 차이가 보이지 않습니다.
- Request 2개를 동시에 보내면 최신 release에서 14.85초, 설치된 것에서 14.88초에 끝났습니다(둘 다 합산 67 tok/s).
- Conversation cache는 최신 release에서도 동작합니다. 이어지는 턴에서 5K token prompt 중 약 90 token만 새로 읽었고 2.3~2.5초가 걸렸습니다.
- 최신 release에서 기능 검사가 통과했습니다: 한자 없는 한국어 답, JSON 추출, ARTEX bridge를 통한 tool 호출(요청한 effort high가 low로 낮춰짐), bridge를 통한 Responses API request.
- Model loading은 최신 release에서 68초, 설치된 것에서 64초였습니다. Engine 0.1.77도 2 slot에서 같은 `0 MiB of VRAM free` 경고를 냅니다.
- 각 실행은 prompt 3개에 500 token씩입니다. 최신 release가 동작하고 느리지 않다는 것을 보여 줄 뿐, 얼마나 빠른지를 말해 주지는 않습니다.
