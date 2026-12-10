# ARTEX 연결

[English](artex-integration.md) | **한국어**

기존 ARTEX는 그대로 사용하고 LocalLLM proxy를 provider endpoint로 사용합니다.

| 설정 | 값 |
|---|---|
| API 형식 | openai-responses |
| Base URL | http://127.0.0.1:18082/v1 |
| Model | qwen4-heretic-tyne-kor |
| API key 입력이 필수인 클라이언트 | local-no-key 같은 비밀이 아닌 자리표시자 |
| 기존 ARTEX 클라이언트 context | 32,000 token |
| 기존 ARTEX 자동 압축 기준 | 약25,600 token |
| 기존 profile effort | high로 저장된 값을 유지 |
| 실제 engine에 전달되는 effort | proxy cap으로 low |

Server slot이64K여도 ARTEX의32K 작업 한도/압축 설정이 자동으로64K가 되는 것은 아닙니다. 이 repository는 ARTEX 설정을 변경하지 않습니다. planner/worker가 동시에 request하면 하나의 ARTEX 작업이 여러 slot을 사용할 수 있습니다.

`add_intent`, `set_goals`, `set_constraints`, `add_task_scope`의 비어 있는 배열 항목 schema를 보완합니다. `record_fact`는 facts 배열과 summary/detail/evidence/confidence/asset_ids를 요구하고, 현재 request에서 확인된 실제 intent ID가 있을 때 해당 ID를 필수값으로 제한합니다. Model이 임의로 만들어낸 ID를 실제 할당 ID로 인정하지 않습니다. 최종 ID 존재·작업 소유권 검증은 ARTEX가 수행합니다.

Proxy는 model에 보내는 tool 정의와 request effort 필드만 조정합니다. 메시지 본문·tool 실행 인수·생성 응답을 임의로 고치지 않습니다. SSE 응답을 streaming 전달합니다. Proxy log에는 request 본문 대신 경로/상태/schema 수정 여부/처리 시간을 기록합니다.

실제 ARTEX 작업과 model 없이 실행 가능한 test는 `tests/`에 있습니다. 작업 산출물, 그래프, 실제 request 기록, JWT를 읽는 관리 tool은 이 repository에 포함하지 않습니다. `tests/fixtures/coding`은 사본에서 실패를 재현하고 수정하는 작은 합성 code입니다. 실제 사용자 프로젝트를 수정하는 시험이 아닙니다.

## Strata 구성으로 연결할 때

Engine만 다르고 compatibility layer는 같은 `compat/proxy.py`입니다. Base URL과 model 이름이 달라집니다.

| 설정 | 값 |
|---|---|
| Base URL | http://127.0.0.1:18091/v1 |
| Model | qwen4-35b-a3b-tyne-kor-multilingual |
| Context | 64K |
| effort | low (bridge cap도 low) |

2026-12-08에 기존 profile을 이 값으로 바꿔 작은 코딩 작업 하나를 끝까지 완료했습니다(290초, test 4개 통과, intent→fact 연결 확인). 처음 연결 검사는 model loading 직후라 ARTEX의 30초 제한에 걸렸고 재시도에서 통과했습니다. 자세한 내용은 [strata.ko.md](strata.ko.md)를 봅니다.
