# Connecting ARTEX

**English** | [한국어](artex-integration.ko.md)

ARTEX is used as it is, with the LocalLLM proxy as the provider endpoint.

| Setting | Value |
|---|---|
| API format | openai-responses |
| Base URL | http://127.0.0.1:18082/v1 |
| Model | qwen4-heretic-tyne-kor |
| Clients that require an API key | A non-secret placeholder such as local-no-key |
| Existing ARTEX client context | 32,000 tokens |
| Existing ARTEX auto-compaction threshold | About 25,600 tokens |
| Effort in the existing profile | Left at the stored value, high |
| Effort actually passed to the engine | low, through the proxy cap |

A 64K server slot does not make ARTEX's 32K task limit or compaction setting 64K automatically. This repository does not change ARTEX settings. When the planner and a worker send requests at the same time, one ARTEX task can use several slots.

The proxy repairs the empty array-item schemas of `add_intent`, `set_goals`, `set_constraints` and `add_task_scope`. For `record_fact` it requires a facts array with summary/detail/evidence/confidence/asset_ids, and when a real intent ID is confirmed in the current request it restricts the ID to that required value. An ID the model made up is not accepted as a real assigned ID. The final check that the ID exists and that the task owns it is done by ARTEX.

The proxy adjusts only the tool definitions sent to the model and the effort fields of the request. It does not rewrite message bodies, tool-call arguments or generated responses. SSE responses are forwarded as a stream. The proxy log records the route, status, whether a schema was repaired, and processing time, not request bodies.

Tests that run without a real ARTEX task or a model are in `tests/`. Task artifacts, graphs, real request records and admin tools that read a JWT are not part of this repository. `tests/fixtures/coding` is a small synthetic piece of code in which a failure is reproduced and fixed on a copy. It is not a test that modifies a real user project.

## Connecting through the Strata configuration

Only the engine differs; the compatibility layer is the same `compat/proxy.py`. The Base URL and the model name change.

| Setting | Value |
|---|---|
| Base URL | http://127.0.0.1:18091/v1 |
| Model | qwen4-35b-a3b-tyne-kor-multilingual |
| Context window | 64K |
| Effort | low (the bridge cap is low as well) |

On 2026-12-08 the existing profile was changed to these values and one small coding task ran to completion (290 s, 4 tests passed, intent→fact link confirmed). The first connection test came right after the model started loading and hit ARTEX's 30-second limit; the retry passed. See [strata.md](strata.md) for details.
