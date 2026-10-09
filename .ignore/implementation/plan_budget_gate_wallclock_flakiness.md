# Implementation Plan: Load-Independent Budget Gate for the Depth-Sweep Test

**Feature Name:** `budget-gate-wallclock-flakiness`
**Plan Status:** 🟢 Completed
**Target Files:**
- `tests/spatial/test_split_constrained_builder.cpp` (`TestBudget`, the `ms < kBudgetMs` 350 ms gate)
- `tests/spatial/test_view_aligned_splitter.cpp` (reference pattern: `depth-vs-axis [informational]` reporting style)
**Architectural References:**
- Backlog entry: `budget-gate-wallclock-flakiness` in `.ignore/todo/todo.md`
- Benchmark fairness doctrine: `.agents/AGENTS.md` §Fairness & Oracle Validation (measurement discipline)
- Companion entry: `depth-sweep-cache-perf-recheck` (the sampling standard this gate should meet)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`TestBudget`'s depth-sweep budget gate is a single-shot wall-clock measurement: `ms < kBudgetMs` (350 ms) evaluated on one sample. The same binary measured 211–234 ms idle but 432 ms under load and tripped the gate (observed during `prim-rec-cache-fingerprint-robustness`: run 1 failed at 432.49 ms while runs 2–3 of the SAME binary measured 269.84/251.63 ms). A gate that fails on machine load rather than on regression trains readers to re-run until green — which is exactly how a real 2× regression slips through.

### 1.2 Goals
- The budget gate fails only on real regressions, never on machine load.
- Keep the 153-build sweep measurable in CI without flaky reds.

### 1.3 Non-Goals
- No changes to the sweep itself (153 builds, scene, oracles, conservation/determinism checks untouched).
- No global timing-infrastructure refactor — only `TestBudget`'s sampling.
- Not the `-24%` performance-claim re-verification (owned by `depth-sweep-cache-perf-recheck`).
- Planning mode: no writes to `tests/**` until unlocked.

## 2. Architectural Principles & Golden Rules
- **Gate on robust statistics:** median (or min) of N ≥ 3 samples, never one shot.
- **Separate gate from information:** the 350 ms cap stays as a coarse sanity bound; fine deltas are reported `[informational]`, matching the existing `depth-vs-axis [informational]` pattern.
- **Oracle parity untouched:** budget measurement must not bypass or weaken the suite's correctness checks (`.agents/AGENTS.md`).
- **No silent tolerance inflation:** the gate must still catch a real 2× regression — robustness cuts noise, not sensitivity.

## 3. Already-Implemented / Baseline State
- `TestBudget` exists in `tests/spatial/test_split_constrained_builder.cpp` with a single-sample `ms < kBudgetMs` (350 ms) check.
- Observed spread on an unchanged binary: 211–234 ms idle, 251–270 ms mild load, 432 ms under load — ~2× run-to-run range at the tails.
- `test_view_aligned_splitter.cpp` already demonstrates the desired reporting split (`[informational]` suffix on non-gating measurements).
- Windows hazard documented in the entry's Note: relinking a test exe while a previous run's process is still exiting fails with `Permission denied` and self-heals on retry — driver scripts should retry once.

## 4. Staged Implementation Breakdown

### Stage 1: Sampling Contract
- **Stage 1, Item 1 (`median-of-n-budget-sample`):** Define the measurement contract inside `TestBudget`: N ≥ 3 timed runs of the budgeted work, gate on the median (document why median over min: min hides intermittent regressions; median absorbs load spikes symmetrically). Warm-up run excluded from the sample.
- **Stage 1, Item 2 (`gate-vs-informational-split`):** Specify the output format: gated line stays pass/fail against 350 ms; per-sample values and median are printed with an `[informational]` marker in the style of `depth-vs-axis [informational]`.
- **Stage 1, Item 3:** Record the wall-clock budget for the gate itself (sampling multiplies test time — N = 3 on a ~250 ms workload ≈ 0.75–1 s, acceptable; state the ceiling).

### Stage 2: Implementation
- **Stage 2, Item 1:** Implement the sample loop and median computation in `TestBudget` — fixed-size sample array, no per-frame allocation (zero-alloc test conventions).
- **Stage 2, Item 2:** Keep `kBudgetMs = 350` as the coarse cap applied to the median; print all samples + median `[informational]` on both pass and fail so a red run carries its own diagnostic.
- **Stage 2, Item 3:** Ensure failure output names the samples (any sample ≥ 2× median is flagged as an outlier in the message, without exempting it from the informational record).

### Stage 3: Verification
- **Stage 3, Item 1:** Idle repeat: run the suite ≥ 10× — zero gate failures across runs.
- **Stage 3, Item 2:** Artificial-load repeat (background CPU stress during the run): zero gate failures — the `Done when` condition "repeated runs under artificial load cannot flip the gate".
- **Stage 3, Item 3:** Real-regression proof: temporarily tighten `kBudgetMs` to just below the measured idle median (or double the workload) and confirm the gate still trips — "a real 2x regression still can".
- **Stage 3, Item 4:** Full ctest pass; the suite's oracle/conservation/determinism checks unaffected.

## 5. Definite Acceptance Criteria
1. `TestBudget` gates on the median of ≥ 3 samples; a single sample can no longer fail the run.
2. Repeated runs under artificial load cannot flip the gate (≥ 10 loaded runs, 0 failures).
3. A genuine ~2× regression (synthesized by tightening the cap or doubling work) still trips the gate.
4. Per-sample and median values are printed `[informational]` on every run.
5. Suite runtime stays within the recorded ceiling; all other suite checks pass unchanged.
