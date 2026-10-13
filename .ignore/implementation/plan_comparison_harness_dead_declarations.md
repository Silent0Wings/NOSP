# Implementation Plan: Comparison Harness Dead Declarations (Link or Remove)

**Feature Name:** `comparison-harness-dead-declarations`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `include/nosp/benchmark/ComparisonHarness.hpp`
- All headers audited: `include/nosp/benchmark/AutomatedReportExporter.hpp`, `include/nosp/benchmark/ReportExporter.hpp`, `include/nosp/benchmark/MetricsCollector.hpp`, `include/nosp/benchmark/Scenario.hpp`, `include/nosp/benchmark/RenderDocHook.hpp`, `include/nosp/benchmark/AcceptanceGate.hpp`, `include/nosp/benchmark/ProfilingHooks.hpp`
**Architectural References:**
- Backlog entry: `comparison-harness-dead-declarations` in `.ignore/todo/todo.md`
- Sibling plan owning the real facility: `.ignore/implementation/plan_comparison_harness.md` (entry `comparison-harness`)

## 1. Problem Statement & Scope

### 1.1 Problem
`include/nosp/benchmark/ComparisonHarness.hpp` declares `Run()` (twice, lines 132/137) and `FormatReportSummary()` (line 146) with zero definitions anywhere in the repository (grep verified 2026-10-06) — any caller gets an unresolved external. The rot is wider than the three named symbols: the entire `ComparisonHarness` class (constructor, `SetConfig`, `GetConfig`, `RegisterDefaultBackends`, `AddBackend`, `ClearBackends`, `BackendCount`, static `GenerateScene`) is declaration-only, and nothing in `src/` or `tests/` includes the header at all. The header advertises the "one shared harness, identical views, identical metrics" of `design_intent.md` §1.2 Fair comparison (①) while the facility does not exist, and the sibling entry `comparison-harness` — which *builds* it — has its own plan and has not executed.

### 1.2 Scope
- Audit every function declaration in `include/nosp/benchmark/` for a definition; produce the definitive dead-list.
- Resolve it by removal (default) or by implementation if `comparison-harness` has executed first — the entry's `implement-or-remove` sub-task.

### 1.3 Non-Goals
- **Building the comparison harness is NOT this entry** — `comparison-harness` (`.ignore/implementation/plan_comparison_harness.md`) owns the backend registry, orbit playback, oracle parity checker, and fair-run protocol.
- No rewrites of timestamped records (`audits/`), no changes to any implemented benchmark component, no CMake changes (nothing compiles the dead declarations today).

## 2. Architectural Principles & Golden Rules
- **A declaration must link:** every function promised in `include/nosp/benchmark/` has exactly one definition under `src/`, or it is gone (the entry's Done-when, verbatim as policy).
- **Keep the file, kill the promises:** the header path must survive — `audits/audit_20261002-194548_Full_NOSP_25_Task_Suite_Audit.md` cites `include/nosp/benchmark/ComparisonHarness.hpp`, and the sibling plan targets this path; deleting the file would strand both references.
- **Plans own their APIs:** when `comparison-harness` executes, it re-declares `Run`/`FormatReportSummary` **together with** their implementations — never declarations first.
- **Reference hygiene:** no broken path may be introduced; the timestamped audit is not edited.
- **English-only, scoped edits:** header surgery only.

## 3. Already-Implemented / Baseline State
- `include/nosp/benchmark/ComparisonHarness.hpp` (148 lines): file-header contract, `HarnessConfig`, `BackendBenchmark`, `HarnessReport` data structs (lines 52–102), the declaration-only `ComparisonHarness` class (lines 105–142), and `FormatReportSummary` (line 146).
- Grep result (entry-verified, re-confirmed this audit): 0 definitions of `HarnessReport Run(...)` / `FormatReportSummary(...)` in `src/`, `tests/`, `include/`; no `ComparisonHarness.cpp` exists anywhere; the only repository mention of the header outside itself is `audits/audit_20261002-194548_Full_NOSP_25_Task_Suite_Audit.md:21`.
- The other seven headers in `include/nosp/benchmark/` each have a same-named implementation under `src/benchmark/` (`AutomatedReportExporter.cpp`, `ReportExporter.cpp`, `MetricsCollector.cpp`, `Scenario.cpp`, `RenderDocHook.cpp`, `AcceptanceGate.cpp`, `ProfilingHooks.cpp`) and test coverage (`tests/benchmark/test_report_exporter.cpp`, `test_scenario.cpp`, `test_renderdoc_hook.cpp`, `test_metrics_collector.cpp`, `test_acceptance_gate.cpp`) — the dead-list is expected to be ComparisonHarness-only, to be re-proven at execution time.
- `.ignore/implementation/plan_comparison_harness.md` exists and targets `include/nosp/benchmark/ComparisonHarness.hpp` plus a new implementation file under `src/benchmark/` for the real build-out.

## 4. Staged Implementation Breakdown

### Stage 1: Declaration Audit
- **Stage 1, Item 1:** Enumerate every function declaration (non-data member) across all eight headers in `include/nosp/benchmark/` and grep for its definition under `src/` — produce the definitive dead-list table (expected: ComparisonHarness ctor + 8 methods + `FormatReportSummary`; confirm no stragglers in the other seven headers).
- **Stage 1, Item 2:** Re-confirm zero includes of `ComparisonHarness.hpp` in `src/`, `tests/`, and any demo target sources — removal cannot break a live consumer.
- **Stage 1, Item 3 (implement-or-remove branch):** Check whether `comparison-harness` has been executed — i.e. a `ComparisonHarness` implementation file now exists under `src/benchmark/` and links. If yes, the entry closes as *implemented* — Stage 2 is skipped, Stage 3 still runs as proof. If no, proceed to removal.

### Stage 2: Removal (default path)
- **Stage 2, Item 1 (`implement-or-remove`):** Remove the `ComparisonHarness` class definition and the `FormatReportSummary` declaration from `ComparisonHarness.hpp`, leaving the data structs (`HarnessConfig`, `BackendBenchmark`, `HarnessReport`) with a short header comment pointing at `.ignore/implementation/plan_comparison_harness.md` as the owning plan that will reintroduce declarations alongside definitions.
- **Stage 2, Item 2:** Re-run the Stage 1 enumeration — every remaining function declaration in `include/nosp/benchmark/` must have a definition; apply the same removal rule to anything newly found (expected: nothing).
- **Stage 2, Item 3:** Record in this plan's Execution Status: the dead-list found, the branch taken (removed vs. implemented), and the audit file that keeps the header path alive.

### Stage 3: Verification
- **Stage 3, Item 1:** Clean configure + full build (`nosp_app`, `nosp_benchmark`, all test targets) exit 0 — nothing referenced the removed symbols.
- **Stage 3, Item 2:** Full CTest green; grep over `src/` and `tests/` finds no reference to `Run(` on a `ComparisonHarness` object, `FormatReportSummary`, `RegisterDefaultBackends`, or `GenerateScene`.
- **Stage 3, Item 3:** `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` both report 0 — `include/nosp/benchmark/ComparisonHarness.hpp` still exists, so the audit's citation stays valid.

## 5. Definite Acceptance Criteria
1. Every function declared in `include/nosp/benchmark/` either links (a definition exists under `src/`) or is gone (entry Done-when) — proven by the Stage 1/Stage 2 enumeration table recorded in this plan's Execution Status.
2. Zero callers reference the removed symbols; a full clean build and CTest run are green.
3. `include/nosp/benchmark/ComparisonHarness.hpp` still exists (audit citation and sibling plan path intact), now free of unimplemented declarations, with the owning-plan comment.
4. Both reference-integrity scripts report 0; no audit or backlog file is edited.
