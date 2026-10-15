# Implementation Plan: Depth-Sweep Cache Perf Recheck (N >= 10, Median + Spread)

**Feature Name:** `depth-sweep-cache-perf-recheck`
**Plan Status:** 🟢 Completed (2026-10-14): −24 % corrected to ≈3 % on the bunny, N = 12; see `depth_sweep_latency.md` "Record cache, re-measured"
**Target Files:**
- `tests/spatial/test_bunny_view_depth_headroom.cpp`
- `tests/spatial/test_view_aligned_splitter.cpp`
- `.ignore/benchmark_results/depth_sweep_latency.md`
- `build/agent_latency/bench_sweep.cpp` (existing measurement harness)
- `.ignore/todo/todo.md`, `.ignore/todo/todo_spatial_splitting.md` (tracker notes carrying the figures)

**Architectural References:**
- Backlog entry: `depth-sweep-cache-perf-recheck` in `.ignore/todo/todo.md` (line 720) and `.ignore/todo/todo_spatial_splitting.md` (line 317)
- Fairness & Oracle Validation in Benchmarks (same instrument, headless, comparable figures): `.agents/AGENTS.md`
- Plan Prompt STEP 1 (measurable acceptance criteria): `.agents/plan_prompt.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
The "-24% on the depth sweep" figure credited to the `SplitConstrainedBuilder` per-primitive record cache — and the "exact compare is unmeasurable" conclusion that justified replacing the fingerprint key — rest on single-run samples while the same binary has been observed varying by ~2x run-to-run (432.49 ms vs 269.84/251.63 ms under the budget-gate observation). A number with no sample count and no spread cannot rank two schemes whose samples overlap (old cache 221.9/231.5/227.2 ms vs exact compare 213.4/216.5/234.0/222.9 ms).

### 1.2 Scope
- Re-measure the depth-sweep timing with N >= 10 samples per variant and publish median + spread.
- Quantify the exact-compare (`std::memcmp`) overhead at real mesh scale instead of asserting it is free.
- Correct or confirm the -24% claim in `.ignore/benchmark_results/depth_sweep_latency.md` and in the tracker notes that quote it.

### 1.3 Non-Goals
- No gate-semantics changes to `TestBudget` / `TestViewDepthSweepBudget` — wall-clock gate flakiness is owned separately by `.ignore/implementation/plan_budget_gate_wallclock_flakiness.md`, which explicitly excludes the -24% re-verification and assigns it to this entry.
- No production-code edits: the record cache in `src/spatial/SplitConstrainedBuilder.cpp` is measured exactly as shipped; the fingerprint scheme is not resurrected.
- Not a re-ruling of the plan's 50 us sweep criterion (recorded NOT MET in `depth_sweep_latency.md`).

## 2. Architectural Principles & Golden Rules
- **Every published perf figure carries N and median/spread** — a lone number is not evidence.
- **One instrument, one fixture, one compiler line** across all variants so deltas are comparable.
- **Measurement only in the harness**: no test gate and no production source is modified for sampling reasons.
- **Record conditions**: compiler, build config, and fixture triangle counts are printed with the figures.
- **Reference hygiene**: report and tracker edits cite only paths that exist.

## 3. Already-Implemented / Baseline State
- `.ignore/benchmark_results/depth_sweep_latency.md` section "Optimisation landed" holds the -24.0% (1830.7 -> 1390.3 us per candidate) and -24.1% (34783 -> 26416 us sweep) table with no N and no spread; the same file's method row says "best-of-8 wall-clock" for the headline measurement only.
- `build/agent_latency/bench_sweep.cpp` exists and already collects 20 samples but prints only best and mean — no median, no spread; the compile line is recorded in `depth_sweep_latency.md` section "Reproduce".
- The exact compare is live: `std::memcmp` against the thread-local `gPrimRecsSrc` byte snapshot (`src/spatial/SplitConstrainedBuilder.cpp`, validity check around the `PrepareArena` hit path); the old fingerprint scheme exists only as a comment describing it.
- Tracker note evidence: prim-rec samples listed in the `prim-rec-cache-fingerprint-robustness` notes of `.ignore/todo/todo.md` and `.ignore/todo/todo_spatial_splitting.md`; ~2x spread documented in `.ignore/implementation/plan_budget_gate_wallclock_flakiness.md`.
- Fixture reality check: harness fixture is 1500 triangles; the largest committed mesh is `external/3d/bunny.obj.txt` at 4968 triangles (`assets/models/README`) — no ~70k-triangle mesh exists in the repository.

## 4. Staged Implementation Breakdown

### Stage 1: Measurement Protocol & Variant Matrix
- **Stage 1, Item 1:** Define the protocol: N >= 10 timed repetitions per variant; extend the harness reporting (`build/agent_latency/bench_sweep.cpp`) to print median and spread (min/max) alongside the existing best/mean, with compiler, build flags, and fixture size in the output header (`repeat-and-report-median` prerequisite).
- **Stage 1, Item 2:** Fix the variant matrix: (a) the shipped exact-compare scheme as-is, (b) a cache-ineligible reference produced harness-side by handing the builder two alternating span contents each iteration so the single-slot cache misses every build (no production switch exists). Record in the report that the fingerprint variant no longer exists as code and is therefore measured only through the historical samples.
- **Stage 1, Item 3:** Fixture census: record the triangle count of every fixture used (1500-triangle harness fixture; 4968-triangle bunny asset) so no figure can later be misattributed to a different scale.

### Stage 2: Run, Measure, Rewrite the Report
- **Stage 2, Item 1:** Run the sweep timing >= 10x per variant on the harness fixture; publish median + spread per variant and compare against the historical 1830.7 / 1390.3 us single-sample pair (`repeat-and-report-median`).
- **Stage 2, Item 2:** `measure-memcmp-at-bunny-scale`: isolate the hit-path `std::memcmp` cost at the 4968-triangle bunny span (4968 x 36-byte `Triangle` = ~179 KB per compare) and at a synthetic ~70k-triangle span (scoped assumption: measured on a synthetic span and labeled as such, since no real mesh that size exists); report absolute us and share of the 1390.3 us per-candidate baseline, with N and spread.
- **Stage 2, Item 3:** Rewrite the "Optimisation landed" table in `.ignore/benchmark_results/depth_sweep_latency.md`: replace the single-sample -24.0% / -24.1% rows with N, median, and spread per variant, and write the verdict — confirmed (medians separated beyond their spreads) or corrected (the new figure replaces the claim).

### Stage 3: Propagate to Tracker Notes & Verify
- **Stage 3, Item 1:** Update the `prim-rec-cache-fingerprint-robustness` notes in `.ignore/todo/todo.md` and `.ignore/todo/todo_spatial_splitting.md` so the -24% claim and the 221.9/231.5/227.2 vs 213.4/216.5/234.0/222.9 sample lists each state N and median/spread, and strike or restate the "exact compare is unmeasurable" sentence using the Stage 2 measurement.
- **Stage 3, Item 2:** Sweep the perf numbers this claim chain quotes in `.ignore/benchmark_results/depth_sweep_latency.md` — each must state N and median/spread; leave unrelated artifacts untouched.
- **Stage 3, Item 3:** Run `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` (both must report 0) and `ctest -R view_aligned_depth_slicing` plus `ctest -R bunny_view_depth_headroom` (both green — the suites are re-run as regression, not modified).

## 5. Definite Acceptance Criteria
1. The -24% record-cache depth-sweep win appears in `.ignore/benchmark_results/depth_sweep_latency.md` as median +/- spread over N >= 10 per variant, with an explicit verdict: confirmed or corrected.
2. Exact-compare overhead is quantified in us and percent at a stated triangle count (real bunny span plus labeled synthetic ~70k span), with N and spread; no "free / unmeasurable" claim remains unsampled.
3. Every perf figure quoted by this entry's claim chain — the `depth_sweep_latency.md` table and the prim-rec tracker notes in both todo files — states N and median/spread.
4. Both `.ignore/scripts` reference checkers report 0; CTest `view_aligned_depth_slicing` and `bunny_view_depth_headroom` remain green.
