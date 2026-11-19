# Implementation Plan: Path segment swap with selector (idea 53, owner label x_16)

**Feature Name:** `path-segment-swap-with-selector`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `path-segment-swap-with-selector`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/53_path_segment_swap_with_selector/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/53_path_segment_swap_with_selector/`):**
- `scripts/run_flow.py`
- `scripts/train_path_selector.py`
- `scripts/swap_policy.py`
- `configs/paths.json`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_16):** Pair 26 (path segment swap scheduler) with 14 so that the selector decides when a swap pays off along the camera path.

**Problem.** Idea 26's network must learn when and what at once. Separating the ranking from the swap decision might generalize better to perturbed paths.

### 1.1 Premise check (2026-11-02)
- **Idea 26 has no verdict**, so there is no result to build on yet. Its run is owner-gated ("ask the owner first"), and its Gate 1 can still report nothing to learn. If it does, this idea ends with the same FAIL.
- **Idea 14's entrants are not idea 26's trees.** Idea 14 compares generic structures, and idea 26 caches K = 5 path-weighted trees. The selector retrains on idea 26's cross-cost matrix and only reuses idea 46's code.
- Model 5 already predicts swaps, so the gate has to beat Model 5 to be a real improvement.

### 1.2 Non-Goals
- No edit to idea 26.
- No new path types.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 26: flow implemented, integrity OK, no verdict.
- No trained idea-14 selector exists. Idea 14 only measures; the predictor is the open sub-task `structure-class-model`, which idea 46 builds.
- `nosp_swap_scheduler` provides `write-path`, `build`, `label` and `gate1`.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
def expected_saving(scores: np.ndarray, resident: int, target: int) -> float: ...
def schedule(poses, selector, swap_cost: float, margin: float) -> np.ndarray: ...
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.
- **Stage 1, Item 4: Pin the import.** This flow imports `playground/46_per_view_selection_regret_loss/scripts/selector_core.py`. The flow hash covers only this idea's `scripts/` and `_shared/*.py`, so a change there would not stale this verdict. Put that file's sha256 in `Params` so that a change re-runs the flow, and record it in the report.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Reuse `nosp_swap_scheduler` to build the bucket and the cross-cost matrix, and run its `gate1` as this flow's pre-check.
- **Stage 2, Item 2:** Train the selector on regime R1 poses, with idea 46's regret loss.
- **Stage 2, Item 3:** Tune the margin on the same path, and score regimes R1 and R2 with measured trace and load costs.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: no swap when the saving is below the cost, and the schedule never names a tree outside the bucket.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every regime x seed: pooled trace + swap cost of the selector schedule / pooled trace + swap cost of Model 5 on the held-out runs <= 0.99

- **GateSpec:** every regime x seed, min 6 units, `ratio_vs_model5 <= 0.99`, baseline: idea 26's Model 5, with its oracle schedule and best fixed tree reported.
- **Pre-check (may end the flow with FAIL):** Idea 26's Gate 1 must pass on the headline path.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/53_path_segment_swap_with_selector/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/path_segment_swap_with_selector/`, never under `build/`.

## 6. Dependencies
- `path-segment-swap-scheduler-run` (owner-gated).
- Idea 46 built.

Heavy runs stay deferred under the owner's build-only rule: `path-segment-swap-with-selector-run` in the backlog holds them.
