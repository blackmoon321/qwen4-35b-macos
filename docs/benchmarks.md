# Benchmarks and verification scope

**English** | [한국어](benchmarks.ko.md)

Measured 2026-12-07 KST; written up 2026-12-08 KST. Machine: an M3-series Mac with 36 GB RAM, which meets the minimum requirement (Apple M3 or later, 36 GB RAM or more). Other apps were running and swap was already in use. The values below are observations in that environment; they do not isolate the effect of a single setting or promise the same speed on another Mac.

## Current defaults: 2×64K / Q8 KV / low

- Confirmed the launch arguments, 65,536 tokens for each of the two slots, and the proxy's low cap.
- The 17 existing compatibility tests pass.
- A real Chat Completions tool call that asked for high was forwarded as low and completed `report_result(value=56)`: about 1.58 s.
- A real Responses request that asked for high was forwarded as low and answered `56`: about 1.28 s.
- Those two requests ran at the same time as a simple functional check. They are not a benchmark of sustained throughput, long context, or accuracy at low.
- A full ARTEX task and a long 60K×2 run have not been done in this configuration.

## Earlier measurement: 3×64K / Q8 KV / high

| Test | Result |
|---|---|
| 3 short requests, 768 output tokens each | 27.9–29.1 tok/s each, 28.57 s in all, 80.65 tok/s combined |
| A single short request, same settings | 28.06 tok/s, 28.65 s in all |
| 60,115 input tokens × 3, recalling values from the start, middle and end | 333.80 s in total, 9/9 values correct, all three responses ended with stop |
| Time to first token for the 3 long inputs | About 118 / 228 / 330 s |
| Real web A + web B + ARTEX | The three requests held slots together for about 97 s |
| Web A | 2,050 output tokens, 15.02 tok/s, 144.04 s including input processing |
| Web B | 1,466 output tokens, 15.67 tok/s, 100.74 s including input processing |
| Real ARTEX coding task | 249 s, 4 tests passed, real intent→fact link, goal completed |
| Peak RSS of the model process | 24.98 GiB (3 short) / 24.99 GiB (long input) / 24.84 GiB (web + ARTEX) |

Generation speed includes thinking tokens. The 768-token limit is there to measure throughput and says nothing about the completeness of the final answer. Prefill of a long input delayed generation for the other requests. RSS includes shared and file-mapped pages and is not GPU-only usage. During the web + ARTEX test, system-wide swap went from about 15.1 to 19.1 GiB, which includes other apps and swap that was already there.

The first attempt, 3×64K with an F16 KV cache, loaded but failed with a Metal OutOfMemory during real concurrent generation. The tests above completed after switching to a Q8 KV cache, Flash Attention on, and microbatch 256.

## Earlier single-slot and thinking comparison

- A single short request at 1×64K / F16 / high: 52.79 tok/s, 19.00 s in all. The cache format, microbatch and system state differ from the 3-slot test above, so the difference cannot be read as the effect of the slot count alone.
- Earlier high/off code-analysis evaluation: high 87/88 (98.9%), off 65/88 (73.9%), mean 28.0 s / 8.6 s. Tool tasks were 6/6 in both modes, mean 17.3 s / 12.6 s.
- Those high/off results cannot be substituted for accuracy at low, and they do not measure a continuous low/medium/high scale. The current model template does not support medium directly.

## Verification of the repository packaging

- 19 tests that run without any record of outside work: the 17 existing compatibility tests, settings precedence and launch arguments, and download resume and integrity-failure handling.
- The pinned official engine archive was actually downloaded, its SHA256 checked, unpacked, and its version printed.
- Downloading the whole model again and starting a new server was not done, to preserve the running installation. The download logic was verified against a small local HTTP fixture.
- Creating and pushing the repository did not modify the running server or ARTEX's source or profiles.

Real conversations, raw logs and ARTEX task records are not stored even in the private repository; only summaries are kept.

---

# Measured 2026-12-08: Strata vs llama.cpp, and Strata tuning

Measured on the same machine (M3-series Mac, 36 GB RAM) with other apps open (12–22 GB of system swap in use). With so few repetitions, differences of a few percent are not read as one being better. Generation speed includes thinking tokens.

## Engine comparison (LoRA applied, MTP off, 1 slot, 64K, low)

<img src="img/bench-engines.svg" width="560" alt="Bar chart. Generation speed on a short input: llama.cpp 47.3, Strata 46.1 tokens per second. Time to the first token of a 10,926-token prompt: llama.cpp 17.5 s, Strata 13.9 s. Start until ready: llama.cpp 10 s, Strata 67 s.">

Medians of 3 runs with a short 79-token input and 2 runs with a long 10,926-token input. Output fixed at 384 tokens, temperature 0, no prompt-cache reuse.

| Configuration | Short input, generation | Long input, first token | Long input, generation | Start to ready |
|---|---|---|---|---|
| Strata, LoRA merged into a Q8 output head | 46.1 tok/s | 13.9 s | 44.1 tok/s | 67 s |
| llama.cpp, LoRA adapter at runtime | 47.3 tok/s | 17.5 s | 45.5 tok/s | 10 s |
| llama.cpp, the same merged output head | 48.1 tok/s | 17.3 s | 46.8 tok/s | 12 s |

- Strata reached the first token of a long prompt about 20% sooner; generation speed was effectively the same.
- "Start to ready" is the time from launching the server until it answers, paid once per launch. llama.cpp maps the model file and loads it lazily (`--load-mode mmap --lazy-mode on`). Strata pre-fills its expert cache before it accepts requests: 47–53 s in the engine log of six starts.
- The llama.cpp production configuration (2 slots, LoRA, built-in MTP) gave 50.6 tok/s on the short input, 19.0 s to the first token of the long input, and 53.3 tok/s generating on the long input.
- Memory: Strata peaked at 25–28 GiB phys_footprint, and system swap rose from 13.9 to 22.8 GiB while it loaded. With llama.cpp about 22 GB of the model is file-mapped (clean) and swap hardly changed. The two figures are accounted differently and cannot be compared directly, but with many other apps open llama.cpp is the lighter load.
- The output head of the two merged configurations has the same SHA-256 (`c12b8ab3…`). All three configurations passed three checks: JSON extraction, a code fix, and a tool call.

## Strata MTP (1 slot, 3 prompts × 500 tokens, temperature 0)

<img src="img/bench-mtp.svg" width="560" alt="Bar chart. Generation speed in tokens per second with MTP off and on: Korean explanation 41.2 and 47.3, Python code 44.7 and 59.6, English explanation 44.7 and 49.9.">

| Prompt | MTP off | MTP on (2 runs) |
|---|---|---|
| Korean explanation | 41.2 tok/s | 46.7 / 47.8 |
| Python code | 44.7 | 59.4 / 59.8 |
| English explanation | 44.7 | 48.9 / 50.8 |

Reading a long prompt slowed from about 760–780 tok/s to 610–710 tok/s. With MTP on it is hard to say Strata still beats llama.cpp to the first token of a long prompt.

## Strata conversation cache (two conversations sent alternately as A1→B1→A2→B2→A3)

| | Cache floor 2560 (engine default) | 512 |
|---|---|---|
| Prompt reuse on a continuing turn | 0 tokens (`skip parking`) | All reused |
| Time for a continuing turn | About 19 s / 12 s | 2.3–2.8 s |

## Strata with 1 slot and 2 slots (MTP on, cache floor 512)

| | 1 slot | 2 slots |
|---|---|---|
| 2 requests sent together, until both finish | 18.8 s | 15.6–15.9 s |
| The request that finished first | 10.0 s | 15.6 s |
| Combined throughput | 53.3 tok/s | 63–64 tok/s |
| A request sent alone (Korean / code / English) | 47 / 59 / 50 tok/s | 33–39 / 41–48 / 37–38 tok/s |

MTP drafting does not run while both slots are generating. With 2 slots the engine warns at start: `0 MiB of VRAM free ... requests may stall` (700 MiB with 1 slot).

## Strata under real ARTEX use (aggregated from the engine log)

<img src="img/bench-artex-tuning.svg" width="560" alt="Bar chart. Before and after tuning under real ARTEX use: prompt tokens reused 37.8% and 80.9%; long prompts re-read by more than half, of 176: 117 and 21; total prompt-processing time 2,948 s and 1,773 s.">

| | Morning: 1 slot, MTP off, cache floor 2560 | Afternoon: 2 slots, MTP on, cache floor 512 |
|---|---|---|
| Requests / total prompt tokens | 197 / 3.45M | 217 / 3.45M |
| Prompt reuse | 37.8% | 80.9% |
| Of 176 prompts of 8K or more, how many re-read more than half | 117 | 21 |
| Total prompt-processing time | 2,948 s | 1,773 s |
| Generation | 48.1 tok/s | About 31 per request, about 63 tok/s for the two together |

- It was not confirmed that the two periods were the same ARTEX task. This compares two periods of use with a similar token total.
- In the afternoon period two requests overlapped for about 80% of the generation time. Prompt size had a median of 16K and a maximum of 41.7K.
- In the afternoon period 25 requests took more than 5 s although fewer than 1,500 new tokens had to be read, and spilling the cache to the SSD took 344 s. Swap was at 21.8 of 22.5 GB at the time. Memory headroom is the bottleneck of this configuration.
- There is no record of a real ARTEX task with 1 slot after the cache was fixed.

## Reasoning effort low / high / off (Strata, `bench/eval_effort.py`)

<img src="img/bench-reasoning-effort.svg" width="560" alt="Bar chart. Code-analysis checks passed of 88: low 87, high 85, off 65. Mean time per task: low 19.2 s, high 33.9 s, off 7.5 s.">

Four code-analysis tasks and three tool tasks, twice per effort level (42 runs in all). Temperature 0.2, seeds 813/814, 4096 output tokens per request. The expected answers were computed beforehand by executing the code.

| | Code analysis, checks | Fully correct | Mean time | Mean tokens (reasoning) |
|---|---|---|---|---|
| low | 87/88 | 7/8 | 19.2 s | 848 (598) |
| high | 85/88 | 5/8 | 33.9 s | 1,649 (1,368) |
| off | 65/88 | 2/8 | 7.5 s | 308 (0) |

| | Tool tasks, checks | Mean time | Mean tokens |
|---|---|---|---|
| low | 58/58 | 10.9 s | 401 |
| high | 58/58 | 17.0 s | 651 |
| off | 58/58 | 14.7 s | 569 |

- The gap between low and high (87 vs 85) is within noise for a sample of two runs per task. It is evidence neither that high is better nor that low is better. Time and tokens at low are about half.
- With reasoning off, tasks that require following values step by step went badly wrong. This matches the trend measured the day before on llama.cpp: off 65/88, high 87/88.
- These are short-code tasks (tens of lines). The result does not carry over as is to large repositories or long agent runs.

## Whole ARTEX tasks (a small local coding task, until 4 tests pass)

| Configuration | Time |
|---|---|
| llama.cpp 32K high (tasks 38, 39) | 264 s, 260 s |
| llama.cpp, after the record_fact fix (task 40) | 190 s |
| llama.cpp 3 slots, alongside 2 web requests (task 42) | 249 s |
| Strata 1 slot, MTP off, default cache floor (task 43) | 290 s |

The Strata record predates the MTP and cache changes. The same task has not been re-run with the current Strata settings, so there is no comparison yet of ARTEX task time between the two final configurations.

---

# Measured 2026-12-09: the newest Strata release against the installed one

The same machine, the same model files, the same settings (2 slots, MTP on, cache floor 512, reasoning low). The installed server (Strata v0.2.28: Control 0.1.75.2, engine 0.1.75.1, the earlier draft layer `a88c15d2…`) was stopped, the newest release (v0.2.29: Control 0.1.77, engine 0.1.77, the newer draft layer `33251c4b…`) was installed into an empty folder with `strata/install.sh`, started with `strata/launch.sh`, measured, and stopped with `strata/stop.sh`; then the installed server was started again and measured once more. `bench/bench_mtp.py`: 3 prompts × 500 tokens, temperature 0, one request at a time.

| Prompt | Installed (4 runs) | Newest (2 runs) | Drafts accepted, installed → newest |
|---|---|---|---|
| Korean explanation | 35.4 / 39.9 / 38.4 / 41.6 tok/s | 42.1 / 40.4 tok/s | 239 of 520 → 249 of 500 |
| Python code | 49.6 / 50.7 / 49.9 / 52.3 | 53.9 / 51.9 | 292 of 414 → 309 of 383 |
| English explanation | 43.1 / 44.1 / 44.6 / 45.0 | 45.1 / 43.2 | 261 of 476 → 266 of 466 |

- The newer draft layer has a few more drafts accepted on all three prompts. Generation speed is within run-to-run noise: about 5% higher on code, no visible difference on English.
- Two requests sent together finished in 14.85 s on the newest release and 14.88 s on the installed one (67 tok/s combined on both).
- The conversation cache works on the newest release: continuing turns reused all but about 90 tokens of a 5K-token prompt and took 2.3–2.5 s.
- Functional checks on the newest release passed: a Korean answer with no Chinese characters, JSON extraction, a tool call through the ARTEX bridge with the requested effort capped from high to low, and a Responses API request through the bridge.
- Loading the model took 68 s on the newest release and 64 s on the installed one. Engine 0.1.77 gives the same `0 MiB of VRAM free` warning with 2 slots.
- Each run is 500 tokens on three prompts; this says the newest release works and is not slower, not how much faster it is.
