# Implementation Plan: Measured frame times for the bunny-instance NOSPNeuralIndexDemo

**Feature Name:** `neural-index-demo-frame-time-evidence`
**Plan Status:** 🟢 Completed (reworked 2026-10-07 after audit `audits/audit_20261007-222345_NeuralIndexDemo_Frame_Time_Evidence.md`)
**Opened:** 2026-10-07 from audit `audits/audit_20261007-123036_...` **W6**. This is `neural-index-demo-bunny-instances` HTP `E` and Risk 1 ("measure the frame time at 1k and 10k, rather than assuming it"), which were not delivered.

**Target Files:**
- `src/spatial/NOSPNeuralIndexDemo.cpp`: a `--bench-frames N` flag and a `--instances {1000|10000}` flag (today only `--smoke` exists, `:216`).
- `.ignore/benchmark_results/neural_index_demo_bunny_instances.md` (new).

**Architectural References:** `.ignore/architectural_solution.md` §3.4 (comparison suite: measure, don't assume); `plan_neural_index_demo_bunny_instances.md` §5 (E row) and §6, Risk 1.

---

## 1. Problem Statement & Scope

### 1.1 Problem
- No evidence file exists, and no frame time was measured.
- The demo draws up to `kDrawCap = 2000` bunny meshes per frame (`NOSPNeuralIndexDemo.cpp:59`, `:355`). The 10k configuration's interactivity is therefore unknown.

### 1.2 Scope
1. `--bench-frames N`: run N frames after 60 warm-up frames on a fixed camera path (the orbit poses already used), with no vsync (`SetTargetFPS(0)`). Print per-phase timings (query, compare, draw submit, total frame) as mean / p50 / p95 / max.
2. `--instances 1000|10000` selects the scene size without a key press.
3. Record the results for 1k and 10k, each with the draw cap engaged and with view-depth on and off, together with the machine (CPU, GPU, driver) and the exact commands.

### 1.3 Non-Goals
- Optimising the demo. If 10k is not interactive, record that and propose a follow-up.

## 2. Golden Rules
- Timing flags never change what is drawn.
- `--smoke` behaviour is unchanged.
- Timings are reported with their distribution, not a single number.

## 3. Baseline
- `smoke_nosp_neural_index_demo` passes.
- `neural_index_demo_scene` covers the query-path correctness and 0 allocations.

## 4. Staged Implementation
**Stage 1, Item 1:** CLI flags; reject bad values with exit 3 (an unknown instance count included). [🟢 Completed]
**Stage 2, Item 1:** Timing with `std::chrono::steady_clock` around the phases. Fixed buffers, so no allocation in the timed loop. [🟢 Completed]
**Stage 3, Item 1:** Run each configuration 3 times; report the median of the means and the spread. Write the evidence file. [🟢 Completed]
**Stage 3, Item 2:** A smoke CTest with `--bench-frames 30 --instances 1000` exits 0. Its numbers are not asserted (it is a timing run). [🟢 Completed]

## 5. HTP Test Matrix
| Cat | Check | Assertion | Status |
|---|---|---|---|
| E | evidence file | 1k / 10k × view-depth on/off; mean / p50 / p95 / max; 3 repeats; commands + machine | 🟢 |
| N | bad flags | exit 3 | 🟢 |
| V | bench smoke | exit 0 | 🟢 |
| D | draw path | identical screenshots with and without `--bench-frames` at the same frame | 🟢 CTest `neural_index_demo_bench_shot_parity` (frame 40 byte-identical; frame 41 differs) |

> **Row D (rework):** the earlier "by construction" argument is replaced by a real screenshot comparison, registered as CTest `neural_index_demo_bench_shot_parity`.

## 6. Acceptance Criteria
- Measured frame-time distributions for 1k and 10k are recorded, with their commands.
- Risk 1 is answered with numbers.

## 7. Rework (2026-10-07, audit_20261007-222345)
| Finding | Fix |
|---|---|
| B1: Query included the oracle | separate Index Query and Oracle Query phases |
| B2: p95 one rank high | nearest-rank `ceil(0.95·n)` |
| W1: claims beyond data | `--draw-cap` and `--bench-gpu`; per-frame visible/drawn counts; evidence rewritten from 35 runs with "supports / does not support" sections |
| W2: D ticked without screenshots | `--shot-frame`/`--shot` + CTest `neural_index_demo_bench_shot_parity` |
| W3: frame timer started late | timer at the loop top; Set View and Present phases |
| W4: smoke checked only the exit code | CMake `-P` driver checks the report rows and the config echo |
| W5: CLI docs and `atoi` | header documents every flag; `std::from_chars` whole-string parsing |
| found during the rework | bench/smoke/shot runs ignore the keyboard (a keystroke corrupted one run) |
