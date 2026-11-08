# Implementation Plan: Per view selection temporal coherence (idea 45, owner label x_8)

**Feature Name:** `per-view-selection-temporal-coherence`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `per-view-selection-temporal-coherence`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/45_per_view_selection_temporal_coherence/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/45_per_view_selection_temporal_coherence/`):**
- `scripts/run_flow.py`
- `scripts/path_poses.py`
- `scripts/coherence_policy.py`
- `configs/paths.json`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_8):** Add a penalty for switching structures between consecutive camera frames, which reduces flicker and rebuild cost.

**Problem.** A per-view choice ignores what the previous frame used. If it flips often, rebuild or swap costs could consume the gain.

### 1.1 Premise check (2026-11-02)
- No trained idea-14 selector exists. Idea 14 only measures; the predictor is the open sub-task `structure-class-model`, which idea 46 builds.
- **Idea 14's poses are not consecutive frames.** They are 1000 directions x 6 shells, so switches can only be measured on new path data. This plan traces paths from `nosp_swap_scheduler write-path` through `nosp_structsel --poses`.
- **The switch price must be measured.** Idea 14 keeps all structures resident and charges nothing for switching. This plan reports results over a declared penalty sweep, as idea 26 does.

### 1.2 Non-Goals
- No flicker perception study: switch count is the only proxy.
- No edit to `SplitStabilizer`, which only stabilizes planes.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 14's recorded full verdict is PASS 9/11, but its gate only checks that entrants ran. Measured on the bunny: uniform-grid wins 50.38 % of views, flatbvh-sah 28.48 %, tinybvh 21.02 %, bvh-index 0.12 %, and nosp-oracle 0 %. View-dependence index 0.4962, per-view oracle gain 4.369 % over the global best (uniform-grid). Its integrity is BROKEN (shared hash).
- Idea 26 has path generation and a lambda sweep, but no recorded verdict. Idea 34 has a hysteresis runtime, also not run.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
def hysteresis(scores: np.ndarray, margin: float) -> np.ndarray: ...  # online
def viterbi(costs: np.ndarray, switch_penalty: float) -> np.ndarray: ...  # offline bound
def switches(schedule: np.ndarray) -> int: ...
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.
- **Stage 1, Item 4: Pin the import.** This flow imports `playground/46_per_view_selection_regret_loss/scripts/selector_core.py`. The flow hash covers only this idea's `scripts/` and `_shared/*.py`, so a change there would not stale this verdict. Put that file's sha256 in `Params` so that a change re-runs the flow, and record it in the report.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Write poses for the great-circle, front-arc and revisit paths, and measure them with `nosp_structsel`.
- **Stage 2, Item 2:** Measure each path's raw selector schedule, then its hysteresis and Viterbi schedules across the penalty sweep.
- **Stage 2, Item 3:** Tune the hysteresis margin on one path set, and score on held-out perturbed runs.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: Viterbi with zero penalty equals per-frame argmin, and a very large penalty yields one constant structure.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every path: hysteresis switch count / raw selector switch count <= 0.5, and pooled hysteresis trace cost / pooled raw selector trace cost <= 1.005

- **GateSpec:** every path, min 3 units, `switch_ratio <= 0.5` and `cost_ratio <= 1.005`, baseline: the same selector with no penalty.
- **Pre-check (may end the flow with FAIL):** If the raw selector switches on fewer than 5 % of frames, the flow ends FAIL "nothing to learn".
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/45_per_view_selection_temporal_coherence/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/per_view_selection_temporal_coherence/`, never under `build/`.

## 6. Dependencies
- Idea 46 built.
- Path tooling from idea 26 is called in place; its run is not required.

Heavy runs stay deferred under the owner's build-only rule: `per-view-selection-temporal-coherence-run` in the backlog holds them.

## Re-run 2026-11-07 (passing-ideas review)

Re-run in full (`run_all.bat --force`) after the shared fixes S1-S3 of `.ignore/review/passing_ideas_2026-11-07.md` (exporter near-first hints, the nosp-oracle row status, and global best never nosp-oracle). Gate, thresholds and view counts unchanged. Log: `.ignore/review/reruns_2026-11-07/45_per_view_selection_temporal_coherence.log`; old verdict: `.ignore/review/old_verdicts_2026-11-07/45_per_view_selection_temporal_coherence.verdict.json`.

| | verdict | detail |
|---|---|---|
| old | FAIL | pre-check: switch rate 0.00516 < 0.05 |
| new | FAIL | pre-check: switch rate 0.00245 < 0.05 |
