# Implementation Plan: Performance Acceptance Gate (Machine Verdict + Script Integration)

**Feature Name:** `performance-acceptance-gate`
**Plan Status:** 🟢 Completed
**Target Files:**
- `include/nosp/benchmark/AcceptanceGate.hpp`, `src/benchmark/AcceptanceGate.cpp`
- `src/benchmark/BenchmarkMain.cpp` (gate driver mode)
- `scripts/run_benchmarks.ps1` (final step + executable-path fix)
- `tests/benchmark/test_acceptance_gate.cpp`
**Architectural References:**
- Backlog entry: `performance-acceptance-gate` in `.ignore/todo/todo.md`
- Entry spec: `.ignore/nosp_architecture_model_view.md` §4 "Key Performance Targets"

## 1. Problem Statement & Scope

### 1.1 Problem
The gate's core exists: `AcceptanceGate::Evaluate` checks P99 inference latency, composite traversal reduction, oracle parity, and allocation count against `AcceptanceThresholds`, and `ExportVerdictMarkdown` writes a human summary — all pinned by `tests/benchmark/test_acceptance_gate.cpp`. What the entry still needs: a machine-readable verdict (JSON) exists nowhere; nothing drives the gate from a real run and turns failure into a non-zero exit code; and `scripts/run_benchmarks.ps1` never calls the gate — worse, its `$BenchExe` looks for the benchmark executable directly under the root `build/` tree while CMake sends all runtime output into `build/bin/` (`CMakeLists.txt:9`, corroborated by the `build\bin\` outputs and `scripts/build.ps1` echoing `build\bin\nosp_app.exe`), so the script cannot even run its benchmark today. The Done-when — the gate runs as the final step of `scripts/run_benchmarks.ps1` — is unmet.

### 1.2 Scope
- Add a gate driver (a `--gate` mode on `nosp_benchmark`) that builds `GateInputMetrics` from a completed run, evaluates, writes JSON + Markdown verdicts, and returns a distinctive exit code.
- Fix the script's executable path and append the gate as its final step with exit-code propagation.
- Unit-test the input mapping and the verdict artifacts.

### 1.3 Non-Goals
- No changes to the frozen gate semantics: the traversal verdict stays on composite cost only (box tests informational, per `gate-on-composite-cost`); thresholds stay as the spec defines them.
- No comparison-harness construction (full-matrix parity records arrive via that entry); no GPU timing (`gpu-timing` is separate); no changes to `scripts/run_benchmarks.bat`.
- **Scoped assumption:** inputs the run cannot supply are reported as `not recorded` and fail closed — a gate that cannot measure a target must not pass it — rather than inventing data.

## 2. Architectural Principles & Golden Rules
- **Spec §4 is the threshold table:** traversal ≥ 20% reduction vs static SAH (gated on composite cost), inference P99 < 0.5 ms CPU / < 0.1 ms GPU, 100% oracle parity, 0 steady-state heap allocations.
- **P99, never mean** for latency (already `inferenceLatencyP99Us`).
- **Fail loudly, fail closed:** absent inputs are `not recorded` verdicts that fail the gate; the script exits non-zero on any failing rule.
- **Two artifacts, one verdict:** every run writes a machine-readable JSON and a Markdown summary from the same `GateVerdict` — no divergent logic.
- **No new dependencies:** JSON via the vendored `external/nlohmann/json.hpp` (already used by `src/benchmark/Scenario.cpp`).

## 3. Already-Implemented / Baseline State
- `include/nosp/benchmark/AcceptanceGate.hpp`: `AcceptanceThresholds` (maxInferenceLatencyUs 500.0, minHeadroomPct 20.0 informational, minCompositeHeadroomPct 20.0 gating, minOracleParityPct 100.0, maxAllowedAllocations 0), `GateInputMetrics` (P99, box/tri/composite figures with Ct = 1.0, Ci = 1.2 defaults, parity, allocations), `TraversalMeasurement`, `GateVerdict` (+ `GenerateMarkdownSummary`), `AcceptanceGate::Evaluate`, `ExportVerdictMarkdown`.
- `src/benchmark/AcceptanceGate.cpp`: rule evaluation — latency rule at lines 38–41, traversal decided on `compositeReductionPct` alone, "not recorded" rendering for hand-built verdicts.
- `tests/benchmark/test_acceptance_gate.cpp`: threshold/verdict/markdown-export tests — green. No non-test caller of `AcceptanceGate` exists (grep).
- `include/nosp/benchmark/MetricsCollector.hpp`: `StatisticalSummary` already carries `p99` (line 57) — the latency input source.
- `scripts/run_benchmarks.ps1` (26 lines): locates the benchmark executable at a stale path directly under the root `build/` tree (the build outputs into `build/bin/`), writes `.ignore/benchmark_results/benchmark_latest.json`, and ends; no gate invocation, no exit-code propagation.
- `.ignore/nosp_architecture_model_view.md` §4: the three key targets (≥ 20% traversal, < 0.1 ms GPU / < 0.5 ms CPU inference, visual parity) — the entry's `traversal-target`, `latency-target`, `parity-target` source; `allocation-target` (0 allocs/frame) comes from the entry itself.

## 4. Staged Implementation Breakdown

### Stage 1: Input Mapping & Verdict Schema
- **Stage 1, Item 1:** Pin the threshold mapping table (spec §4 → `AcceptanceThresholds` field → rule name) in this plan's Execution Status, including the CPU/GPU latency profile choice (default: CPU 500 µs; GPU 100 µs profile selectable).
- **Stage 1, Item 2:** Define the gate-input sources for a benchmark run: backend name and cross-backend `VisibleCount` equality → `oracleParityPct` (parity computed from data, never defaulted to 100 when data exists); `MetricsCollector` summaries → `inferenceLatencyP99Us`; traversal counters → box/tri/composite reduction; alloc-guard evidence → `steadyStateAllocations`. Anything absent is flagged `not recorded`.
- **Stage 1, Item 3:** Define the JSON verdict schema: overall state (`PASS` / `FAIL` / `INCOMPLETE`), per-rule `{ruleName, passed, measuredOn, actualValue, thresholdValue, message}`, and the `TraversalMeasurement` block.

### Stage 2: Driver, Exports, Script Wiring
- **Stage 2, Item 1:** Add a `--gate` mode to `src/benchmark/BenchmarkMain.cpp`: after the benchmark cases complete, build `GateInputMetrics` per Stage 1, call `AcceptanceGate::Evaluate`, and write `.ignore/benchmark_results/acceptance_verdict.json` plus `acceptance_verdict.md` (reusing/extending `ExportVerdictMarkdown`); exit codes: 0 = PASS, 2 = FAIL, 3 = INCOMPLETE (missing inputs).
- **Stage 2, Item 2:** Extend `src/benchmark/AcceptanceGate.cpp` with the JSON export (mirroring the `GateVerdict` fields exactly; schema pinned in Stage 1, Item 3).
- **Stage 2, Item 3 (`gate-output`):** Fix `scripts/run_benchmarks.ps1`: point `$BenchExe` at `build\bin\nosp_benchmark.exe`, then as the **final step** invoke the same executable with `--gate` and propagate its exit code (`exit $LASTEXITCODE`) so a failing gate fails the script.
- **Stage 2, Item 4:** Wire the four entry sub-tasks to concrete rules if any remain unmapped: `traversal-target` (composite ≥ 20% — box-test figure reported beside it), `latency-target` (P99), `parity-target` (100% across every backend the run measured), `allocation-target` (0, fed by alloc-guard evidence or `not recorded`).

### Stage 3: Verification
- **Stage 3, Item 1:** Unit tests in `tests/benchmark/test_acceptance_gate.cpp`: fixture JSON → `GateInputMetrics` known-answer mapping; JSON verdict written and parseable with the schema fields; exit-code decision table (PASS/FAIL/INCOMPLETE).
- **Stage 3, Item 2:** End-to-end: run `scripts/run_benchmarks.ps1` on a benchmarks-enabled build — `benchmark_latest.json` is produced, the gate step executes last, both verdict files appear under `.ignore/benchmark_results/`, and a deliberately failing threshold flips the script's exit code to non-zero.
- **Stage 3, Item 3:** Full CTest green; `node .ignore/scripts/check-orphan-references.js` reports 0 (new verdict files are outputs, not references).

## 5. Definite Acceptance Criteria
1. `scripts/run_benchmarks.ps1` executes the gate as its final step and exits non-zero when any measured rule fails (entry Done-when + `gate-output`); the executable-path fix means the script runs at all on the repo's `build\bin\` layout.
2. Every run writes `acceptance_verdict.json` (machine-readable, schema of Stage 1 Item 3) and `acceptance_verdict.md` (human summary) — both artifacts exist for the recorded run.
3. Thresholds match spec §4: composite traversal ≥ 20% (box tests informational only), P99 latency < 500 µs CPU (< 100 µs GPU profile available), parity = 100%, allocations = 0 — pinned by unit tests (`traversal-target`, `latency-target`, `parity-target`, `allocation-target`).
4. Parity is computed from run data when present; missing inputs yield `not recorded` + `INCOMPLETE` (exit 3), never a silent pass.
5. Full CTest green; no change to `AcceptanceGate`'s frozen composite-gating semantics.
