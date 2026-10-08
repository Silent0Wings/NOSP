# Audit: neural-index-demo-frame-time-evidence (NOSPNeuralIndexDemo bench mode + evidence)

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap.
> - **Case 2: Verdict GOOD (Minor / Optional Improvements)**
>   - *Action*: Core code is safe and operational. Review non-blocking suggestions in *Needs Work* or *Out of Scope* only if user requests polish.
> - **Case 3: Verdict MEDIUM / NEEDS WORK (Gaps or Bugs Present)**
>   - *Action*: Functional gaps or bugs exist. Execute the numbered steps in **Prioritized Action List** in order, re-run tests, and update the audit.
> - **Case 4: Verdict BAD (Broken or Misaligned Implementation)**
>   - *Action*: Implementation contradicts spec or has critical flaws. **Halt dependent work.** Resolve critical items in **Prioritized Action List** immediately.
> - **Case 5: Verification Blocked / Incomplete (Environment / Tool Limit)**
>   - *Action*: Static read complete but runtime unverified. Inspect **Assumptions & Limits**, resolve build/test environment, execute verification, and re-audit.

- **Date:** 2026-10-07 22:23:45 (start) to 22:25:43 (local clock).
- **Scope:** the work of sub-agent `f7e3f2a0-…` (provider xiaomi, effort 3) and its coordinator on `neural-index-demo-frame-time-evidence`:
  - `src/spatial/NOSPNeuralIndexDemo.cpp`: +110 / −3 lines; bench flags, timing, report;
  - `CMakeLists.txt:1005-1013`: `neural_index_demo_bench_smoke`;
  - `.ignore/benchmark_results/neural_index_demo_bunny_instances.md`;
  - `.ignore/implementation/plan_neural_index_demo_frame_time_evidence.md` (status and HTP column);
  - the entry in `.ignore/todo/todo.md` and its mirror in `todo_benchmarking.md:76`.
- **Target/Oracle:** `plan_neural_index_demo_frame_time_evidence.md` (§1.2 Scope, §2 Golden Rules, §4 Stages, §5 HTP); the todo entry (sub-tasks, HTP, Done-when); the user's standing rule "never guess, test; claims only at measured scope".
- **Method:**
  - full read of the bench code path (CLI `:254-296`, loop `:365-500`, stats/report `:66-92`) and the CTest block;
  - build check (`ninja: no work to do`, so the binary is current);
  - `ctest -R neural_index` → 4/4 pass;
  - 6 bad-flag runs (all exit 3);
  - **3 independent benchmark re-runs** (1k off, 10k on, 10k off, 120 frames);
  - spot-checks of the evidence file's median and spread arithmetic.
- **Overall verdict:** **MEDIUM**
- **Alignment score:** **76.9 %** (9 met, 2 partial, 2 missed of 13): (9 + 0.5 × 2) / 13.

## Summary
- **What works:** the bench mode is implemented and wired: `--bench-frames`, `--instances` and `--view-depth`, 60 warm-up frames, vsync off, per-phase `steady_clock` timing into pre-reserved buffers, and a mean / p50 / p95 / max report. Bad flags exit 3 (verified), and the CTest smoke passes. The evidence file covers all 4 configurations × 3 repeats with machine and commands, and its arithmetic is correct.
- **The CPU per-phase numbers reproduce:** my re-runs are within about 10 % for Query and Compare.
- **Problems are in what is measured and what is claimed:**
  - the "Query" phase also times the brute-force oracle;
  - "Total Frame" is dominated by present / compositor waiting (1k and 10k give the same ~17–18 ms in my runs);
  - yet the evidence and the todo Result conclude that the draw cap limits rendering cost and that 10k "remains interactive (~20 ms)";
  - the HTP `D` row (identical screenshots) was ticked green without any screenshot.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | `--bench-frames N`: 60 warm-up frames, `SetTargetFPS(0)` | plan §1.2.1 | MET | `NOSPNeuralIndexDemo.cpp:263-268, 292-296, 367, 412` | |
| R2 | `--instances 1000\|10000`; bad values → exit 3 | plan §1.2.2, Stage 1 | MET | `:269-288` | Verified: `0`, `abc`, `500`, `maybe`, `--bogus`, missing value → exit 3 |
| R3 | Per-phase timing (query / compare / draw submit / total), mean / p50 / p95 / max | plan §1.2.1, Stage 2 | PARTIAL | `:413-489`, `:66-92` | Query includes the oracle (B1); Total omits pre-frame work (W3); p95 rank (B2) |
| R4 | No allocation in the timed loop | plan Stage 2 | MET | reserves `:354-363`; `push_back` within capacity | Static |
| R5 | Evidence: 1k / 10k × view-depth on/off, 3 repeats, machine, commands | plan §1.2.3, HTP E | MET | evidence file §1–2 | |
| R6 | Median of means and spread | plan Stage 3 | MET | e.g. 1k off: means 8.710 / 7.231 / 8.424 → median 8.424, spread 1.479 | Spot-checked 4 cells |
| R7 | Conclusions only at measured scope | Golden Rules; user rule | MISSED | evidence "Observations"; todo Result | W1 |
| R8 | Bench smoke CTest exits 0 | plan Stage 3, Item 2; HTP V | MET | `CMakeLists.txt:1006-1013`; `neural_index_demo_bench_smoke` passed (5.9 s) | Checks only the exit code (W4) |
| R9 | HTP D: screenshots identical with and without `--bench-frames` | plan §5 | MISSED | plan §5 note: "pixel screenshots … were **not** captured" | Ticked 🟢 / `[x]` anyway (W2) |
| R10 | `--smoke` behaviour unchanged | plan Golden Rules | MET | `smoke_nosp_neural_index_demo` passed | |
| R11 | Timing flags never change what is drawn | plan Golden Rules | MET | the draw path in `:440-480` is identical in both modes; only `SetTargetFPS` differs | Static |
| R12 | Backlog: ticks backed by evidence; accurate Result | project convention; `followup-backlog-tick-correction` rule | PARTIAL | todo entry: all `[x]`; Result says "~20 ms" | D ticked falsely; Result contradicts the evidence file's own qualified conclusion |
| R13 | A view-depth selector for the on/off configurations | plan §1.2.3 (implied) | MET | `:277-284, 345` | Necessary addition |

## Findings

### Bugs
#### B1 [Medium] The "Query" phase times the brute-force oracle as well as the index — `src/spatial/NOSPNeuralIndexDemo.cpp:418-421` — Static
- **What:** `tQueryStart … neuralIndex.Query(frustum, visibleNeural); bruteIndex.Query(frustum, visibleBrute); … tQueryEnd`. The reported "Query" is index plus oracle.
- **Trigger/Impact:**
  - The evidence attributes the whole phase to the index. Its observation "view-depth slicing significantly improves query times (0.08 ms → 0.04 ms)" compares two sums that each include a constant O(n) oracle term.
  - The index's own query time, the quantity the demo exists to show, is not reported. Its share is unknown, so this was not measured in the audit (Static).
- **Fix:** time the two calls separately and report both rows:
  ```cpp
  const auto t0 = clock::now(); neuralIndex.Query(frustum, visibleNeural);
  const auto t1 = clock::now(); bruteIndex.Query(frustum, visibleBrute);
  const auto t2 = clock::now();
  res.indexQueryMs.push_back(ms(t1 - t0)); res.oracleQueryMs.push_back(ms(t2 - t1));
  ```
  Then re-run the 4 configurations and rewrite the view-depth observation from the index-only row.

#### B2 [Low] p95 uses `floor(n·0.95)` as a 0-based index — `src/spatial/NOSPNeuralIndexDemo.cpp:73`
- **What:** `values[size * 0.95]`. For n = 120 this picks index 114 (the 115th value), while nearest-rank p95 is index 113 (`ceil(0.95·n) − 1`). For n = 20 it returns the maximum.
- **Impact:** p95 is biased upward by one rank; this is small at 120 frames.
- **Fix:** `values[std::max<std::size_t>(1, std::ceil(0.95 * n)) - 1]`.

### Needs Work
#### W1 [Medium] Evidence and backlog conclusions exceed what was measured — `.ignore/benchmark_results/neural_index_demo_bunny_instances.md` ("Observations"), `.ignore/todo/todo.md` (entry Result)
- **Gap:**
  1. **"The draw cap is effectively limiting the rendering cost":** no run varied `kDrawCap`, and GPU time is not measured. "Draw Submit" (`:448-455`) is CPU-side `DrawMesh` submission only; GPU execution happens inside `EndDrawing`.
  2. **"10k remains interactive (~15–20 ms)", repeated in the todo Result as "~20 ms":** in my re-runs (2026-10-07 22:24, same binary, 120 frames):

     | Config | Query | Compare | Draw Submit | Total Frame mean / p95 |
     |---|---|---|---|---|
     | 1k off | 0.084 | 0.020 | 0.815 | **17.04 / 37.40** |
     | 10k on | 0.596 | 0.353 | 1.878 | **18.02 / 25.93** |
     | 10k off | 1.250 | 0.272 | 2.396 | 26.54 / 61.34 |

     1k and 10k give **the same** Total Frame, so Total is dominated by present / compositor waiting, not by the scene. It cannot support any statement about 10k interactivity or the draw cap.
  3. **To its credit,** the coordinator's own "Reproducibility Check" section already says Total is load-dependent. But the "Observations" section above it and the todo Result still state the unqualified claim.
- **Work required:**
  1. Measure GPU time: a `glFinish` / `rlDrawRenderBatchActive` + `glFinish` before `tDrawEnd` in a separate `--bench-gpu` mode, or GL timer queries.
  2. Run `kDrawCap ∈ {500, 1000, 2000, ∞}` at 10k (make the cap a bench flag).
  3. Rewrite "Observations" so each sentence cites a measured row, and drop the claims that no data supports.
  4. Fix the todo Result line.

#### W2 [Medium] HTP D ("identical screenshots with and without `--bench-frames`") ticked without screenshots — plan §5 note, todo entry HTP `[x] D`
- **Gap:** the plan's own note says the screenshots were not captured and argues equality "by construction". The code-path argument is sound (R11), but the row asserts a measured image comparison. Ticking it contradicts the tick rule recorded in `followup-backlog-tick-correction`.
- **Work required:** either add `--smoke-shot <png>` (the pattern the other demos use) and compare frame k for `--smoke k` vs `--bench-frames …` at the same pose, recording the result; or untick D and label it "code-path argument only".

#### W3 [Low] "Total Frame" starts after the per-frame setup — `src/spatial/NOSPNeuralIndexDemo.cpp:365-413`
- **Gap:** input handling, `neuralIndex.SetView(cam)` (the view-dependent re-partition) and `FrustumFromCamera` run before `tFrameStart`, so "Total" omits them. `SetView` is part of the index's per-frame cost.
- **Work required:** start `tFrameStart` at the top of the loop body, and time `SetView` as its own phase.

#### W4 [Low] Bench smoke checks only the exit code — `CMakeLists.txt:1006-1013`
- **Gap:** if the report stopped printing, or printed zeros, the test would still pass.
- **Work required:** set `PASS_REGULAR_EXPRESSION "--- BENCHMARK REPORT ---"`, or better, have a small wrapper assert 4 phase rows with finite, positive means.

#### W5 [Low] CLI strictness changed beyond the plan, and `atoi` still accepts trailing junk — `src/spatial/NOSPNeuralIndexDemo.cpp:263-288`
- **Gap:**
  - Any unknown flag now exits 3. Previously flags were ignored. The dashboard launches with no arguments (`scripts/dashboard.html:553-575`), so nothing breaks today, but the file header (`:1-20`) does not document the new flags or the strictness.
  - `--bench-frames 12abc` and `--smoke 5x` are accepted through `atoi`.
- **Work required:** document the flags in the header; parse with `std::from_chars` and reject partial parses.

### Out of Scope / Misaligned
None found. The `--view-depth` flag (R13) is a necessary part of the scope.

### Good
- **The bench mode is clean and isolated:** timings go into vectors reserved to N before the loop. The report is printed after `CloseWindow()`. The draw path is identical in both modes (only `SetTargetFPS` differs). `--smoke` still passes.
- **CLI validation works:** all 6 malformed inputs exit 3 (verified).
- **The evidence file is complete and arithmetically correct:** 4 configurations × 3 repeats × 4 phases × 4 statistics, machine, exact commands, and medians and spreads checked on 4 cells.
- **The CPU per-phase numbers reproduce:** Query 0.084 vs 0.086 (1k off); 0.596 vs 0.537 (10k on). Compare 0.353 vs 0.349 (10k on).
- **The coordinator's honest qualification:** the re-run section reports that Total Frame is load-dependent rather than hiding the drift. This is the right instinct; it just was not carried into the conclusions.

## Prioritized Action List
1. **B1:** split the index and oracle query timers; re-run the 4 configurations; rewrite the view-depth observation from the index-only row.
2. **W1:** measure GPU time and vary the draw cap; rewrite "Observations" from measured rows only; fix the todo Result line ("~20 ms").
3. **W2:** capture and compare the D-row screenshots, or untick D with an explicit note.
4. **W3:** start the frame timer at the top of the loop; add a `SetView` phase.
5. **W4, W5, B2:** report-content check in CTest; `from_chars` parsing and header docs; nearest-rank p95.

## Assumptions & Limits
- **The agent's original runs cannot be reproduced exactly:** machine load at the time is unknown. My re-runs are single runs (not 3 repeats) of 3 of the 4 configurations; 1k with view-depth on was not re-run.
- **The oracle's share of "Query" (B1) was not measured,** because that needs a code change. The finding is from reading the code.
- **Attribution:** the CMake hunk and the todo/plan edits were attributed to this task by content. Other agents edited the same files in the same session, and there is no commit separating them.
- **Not re-audited here:** other plans whose status lines also changed in this session (e.g. `e09-held-out-absence-invariant`, now 🟢; `viewerpresets-orbit-adapter-unification`, `scenedraw-parity-evidence-correction`, `plan_section_i_examples_closure_gate.md`). They are outside this audit's scope.
- **No mutation by the auditor:** no source, plan or todo file was modified, and no git command was run. The only side effects are three benchmark runs and one CTest run.
