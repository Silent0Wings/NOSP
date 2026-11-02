# Implementation Plan: Failure mining curriculum (idea 48, owner label x_11)

**Feature Name:** `failure-mining-curriculum`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `failure-mining-curriculum`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/48_failure_mining_curriculum/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/48_failure_mining_curriculum/`):**
- `scripts/run_flow.py`
- `scripts/mine_hardness.py`
- `scripts/train_weighted.py`
- `configs/curriculum.json`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_11):** Train 09 or 14 on the views where the 01-06 baselines lose worst, with hard-example reweighting.

**Problem.** Mean cost hides the views where a model does worst. Reweighting may improve those views if they are learnable and not simply noisy.

### 1.1 Premise check (2026-11-02)
- **Mining from the recorded results of ideas 01-06 would leak.** Their per-view rows are for held-out views, and their splits differ from this flow's. This plan mines out-of-fold errors inside the training set, using the same idea of a hardness score.
- Hard views may be hard because they have no learnable pattern. The worst-decile criterion makes that outcome visible.
- This plan starts with idea 09, because idea 14 has no model yet. A selector arm can follow idea 46.

### 1.2 Non-Goals
- No change to which views are held out.
- No use of held-out views for hardness.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 09's recorded full verdict is PASS 3/3, with model / depth-2 heuristic cost 0.9601, 0.9821 and 0.9449 per seed and model / label tree 0.9795, 1.0019 and 0.9640. Its integrity is BROKEN (flow hash), so it does not count until re-run.
- `train_recursive_predictor.py` trains the model; a per-sample weight would be added in this idea's own trainer.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
def out_of_fold_hardness(train_views, folds: int, seed: int) -> np.ndarray:
    # measured model cost / label-tree cost per view, from models that never saw it
def weights(hardness: np.ndarray, cap: float) -> np.ndarray: ...
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Compute k-fold, out-of-fold hardness on training views with a measured cost per view.
- **Stage 2, Item 2:** Train the weighted arm with capped weights, and retrain the control with the same seeds.
- **Stage 2, Item 3:** Score both arms on held-out views, pooled and on the worst decile. The decile is defined by the control's cost, so it is fixed before comparing.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: a held-out view can never enter the hardness fold, and weights are capped and normalized.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every seed: pooled curriculum cost / pooled control cost on the held-out views <= 0.99, and pooled worst-decile curriculum cost / pooled worst-decile control cost <= 0.97

- **GateSpec:** every seed, min 3 units, `ratio_vs_control <= 0.99` and `worst_decile_ratio <= 0.97`, baseline: idea 09's recipe with uniform weights.
- **Pre-check (may end the flow with FAIL):** None.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/48_failure_mining_curriculum/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/failure_mining_curriculum/`, never under `build/`.

## 6. Dependencies
- Re-run idea 09 to confirm the base.

Heavy runs stay deferred under the owner's build-only rule: `failure-mining-curriculum-run` in the backlog holds them.
