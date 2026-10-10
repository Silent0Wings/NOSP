# Implementation Plan: GPU timer queries per render pass in NOSPNeuralIndexDemo

**Feature Name:** `gpu-timer-queries-demo`
**Plan Status:** 🟡 Planned
> [!NOTE]
> Source: solutions supplied by the user on 2026-10-07 and recorded in `.ignore/open_questions.md` (P2, A1, A6). Facts marked *verified* were checked in this repository; everything else is the received method, not yet measured.

**Target Files:** `src/spatial/NOSPNeuralIndexDemo.cpp`; `cmake/scripts/neural_index_demo_check.cmake`; `.ignore/benchmark_results/neural_index_demo_bunny_instances.md`.

**Architectural References:** `.ignore/architectural_solution.md` §3.4 (measure, don't assume) and §3.5 (rendering); `plan_neural_index_demo_frame_time_evidence.md`.

## 1. Problem & Scope
- `--bench-gpu on` brackets the bunny draws with `glFinish`. That forces a full CPU–GPU sync, so it measures forced-sync completion latency, not GPU execution time: 196 ms for 2,000 bunnies, while unsynchronised frames take 18 ms.
- The pipelined per-pass GPU cost is unmeasured (A1), and A6 (superlinear `glFinish` growth) cannot be closed without it.
- **Scope:**
  - non-blocking GPU timer queries per pass: clear, grid, bunnies, sub-volumes, HUD, and the whole frame;
  - an empty-interval baseline;
  - `glFinish` mode kept, but relabelled "forced-sync latency".
- **Non-Goals:** optimising any pass; cross-GPU runs (`cross-gpu-transfer-benchmark`).

## 2. Golden Rules
- **Never stall the pipeline to read results:** read through `GL_QUERY_RESULT_AVAILABLE`, 2 or more frames late, from a query ring.
- **No nested `GL_TIME_ELAPSED`:** use `GL_TIMESTAMP` markers (`glQueryCounter`) at pass boundaries; pass time = t[i+1] − t[i].
- **Timing modes never change the pixels:** verified by the existing `neural_index_demo_bench_shot_parity` with `--bench-gpu timer`.
- **Zero allocation in the frame loop:** a fixed query ring and pre-reserved sample vectors.

## 3. Baseline (verified 2026-10-07)
- `libraylib.a` exports `glfwGetProcAddress` and the glad pointers `glad_glQueryCounter` and `glad_glGetQueryObjectui64v`. The context is OpenGL 3.3, where timer queries are core.
- `DrawMesh` issues its draw immediately (`external/raylib/src/rmodels.c`, `rlDrawVertexArray`). Grid lines and HUD text are batched until a flush or `EndDrawing`.
- The bench mode already has phases, `--bench-gpu on|off`, nearest-rank p95, a report config echo, and keyboard isolation.

## 4. Staged Implementation
**Stage 1, Item 1:** `--bench-gpu off|timer|finish`. `on` stays an alias for `finish`, and the help names `finish` "forced-sync latency". Bad values exit 3.

**Stage 1, Item 2:** a `GpuTimer` helper local to the demo:
- function pointers loaded once via `glfwGetProcAddress` (`glGenQueries`, `glDeleteQueries`, `glQueryCounter`, `glGetQueryObjectiv`, `glGetQueryObjectui64v`, `glGetQueryiv`);
- if any pointer is null, or the `GL_TIMESTAMP` counter has 0 bits (`glGetQueryiv(GL_TIMESTAMP, GL_QUERY_COUNTER_BITS)`), report "timer unavailable" and exit 3 in timer mode;
- RAII: the queries are deleted before `CloseWindow`.

**Stage 2, Item 1:** per frame, K = 7 markers in ring slot `frame % 8`:
- `t0` after `BeginDrawing`;
- `t1` after clear;
- `t2` after grid, `t3` after bunnies, `t4` after sub-volumes, `t5` after HUD;
- `t6` an empty marker (baseline = `t6 − t5`).

Call `rlDrawRenderBatchActive()` before each marker, so batched work lands in its own interval. Timer mode only; this ordering change is checked by the shot-parity test.

**Stage 2, Item 2:** at the start of each frame, poll the slots that are 2 or more frames old. If their results are available, read and record them; if a slot must be reused before it is available, count a "stalled read" and block (reported, expected 0).

**Stage 2, Item 3:** after the loop, drain the pending slots before `CloseWindow`. Report the GPU phases with mean, p50 (nearest rank), p95 and max, plus the stalled-read count and the timestamp counter bits.

**Stage 3, Item 1:** CTest:
- `neural_index_demo_check.cmake` gets `MODE=gpu`: the report has every GPU phase row, all ≥ 0, with Bunnies > 0;
- `bench_shot_parity` gains a timer-mode capture, which must be byte-identical to the smoke capture.

**Stage 3, Item 2:** measurement (ask the user before running): 10k with caps 500 / 1,000 / 2,000 / all, plus 1k; 3 repeats; record the results in the evidence file.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| U | report rows | all GPU phases present; Bunnies GPU > 0; stalled reads == 0 at 120 frames |
| D | pixels | timer-mode frame 40 byte-identical to the smoke frame |
| N | unsupported | a null pointer or 0 timestamp bits → exit 3 with a message |
| G | sync-free | timer-mode Total Frame median within 10 % of off-mode on the same config (it must not reintroduce a stall) |
| E | evidence | per-pass GPU ms vs draw count; A6 closes if Bunnies GPU scales about linearly (fit slope reported) |

## 6. Acceptance Criteria
- Per-pass pipelined GPU times are recorded for 1k and 10k across draw caps.
- A1 is answered with numbers.
- A6 is closed or escalated by the linearity result.
- The timing mode is shown not to change pixels and not to stall.

## 7. Plan Review (2026-10-10, planning pass; no code changed)
- Method valid (one in-order context queue; `GL_TIMESTAMP` markers; readback ≥ 2 frames late). Four corrections, now sub-tasks in `todo_benchmarking.md`: report the GPU frame **period** `t0(n+1) − t0(n)` as well as the in-frame pass sum (the sum omits present and idle gaps and cannot be compared to the 18 ms CPU plateau); the "within 10 % of off-mode" G gate is trivially satisfied on the plateau, so add stalled reads = 0 and a CPU timer on the poll (< 0.05 ms median); declare the A6 linearity criterion before measuring (recommended: per-draw ms at cap 2,000 within 1.25× of cap 500, slope and R² printed); renaming `--bench-gpu on` changes the config echo matched literally by `cmake/scripts/neural_index_demo_check.cmake:33`, so update the driver in the same change.
- Verified today: nearest-rank p50/p95 (`NOSPNeuralIndexDemo.cpp:146-162`), `glFinish` bracketing (`:619-623`), `SetTargetFPS(0)` in bench mode (`:503`).
