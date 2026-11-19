# Implementation Plan: Per view selection with knn fallback (idea 40, owner label x_3)

**Feature Name:** `per-view-selection-with-knn-fallback`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `per-view-selection-with-knn-fallback`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/40_per_view_selection_with_knn_fallback/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/40_per_view_selection_with_knn_fallback/`):**
- `scripts/run_flow.py`
- `scripts/entrant_confidence.py`
- `scripts/fallback_policy.py`
- `configs/fallback.json`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_3):** Use 14's per-view selector, gated by 29's confidence idea. When confidence is low, fall back to kNN from the nearest known views or to a safe default. Restrict kNN to the same mesh and measure on held-out views. Log how often the fallback fires.

**Problem.** A selector that is wrong on a hard view can cost more than always using the global best. A fallback bounds that loss and makes its frequency visible.

### 1.1 Premise check (2026-11-02)
- No trained idea-14 selector exists. Idea 14 only measures; the predictor is the open sub-task `structure-class-model`, which idea 46 builds.
- **Idea 29 has no run.** Its code is complete, but its gate is not frozen and no verdict exists, so its confidence signal is not yet known to be calibrated. It also works on plane-bin cost vectors, not structure entrants, so this idea computes the same three signals on the sidecar's entrant costs.
- **The safe default is uniform-grid, not the axis-split baseline.** Costs here are on idea 14's scale, where the global best is uniform-grid. Axis-split is not one of the entrants that win.
- **A same-mesh firing rate says little about idea 17.** To serve as that diagnostic, the selector must also run on other meshes, so that arm is reported and not gated.

### 1.2 Non-Goals
- No cross-mesh kNN: idea 31 failed it, 0/5.
- No edits to idea 29: its calibration script is called, not changed.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 14's recorded full verdict is PASS 9/11, but its gate only checks that entrants ran. Measured on the bunny: uniform-grid wins 50.38 % of views, flatbvh-sah 28.48 %, tinybvh 21.02 %, bvh-index 0.12 %, and nosp-oracle 0 %. View-dependence index 0.4962, per-view oracle gain 4.369 % over the global best (uniform-grid). Its integrity is BROKEN (shared hash).
- `fit_gate.py` in idea 29 holds the conformal calibration. `nosp_knn_confidence` reads plane-bin datasets, so it does not apply to entrant costs directly.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
@dataclass(frozen=True)
class Choice:
    entrant: int
    source: Literal["selector", "knn", "global_best"]

def signals(pose, knn_index, k: int) -> tuple[float, float, float]:
    # distance, vote margin, agreement, from neighbours' measured entrant costs
def decide(pose, selector, knn_index, thresholds) -> Choice: ...
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.
- **Stage 1, Item 4: Pin the import.** This flow imports `playground/46_per_view_selection_regret_loss/scripts/selector_core.py`. The flow hash covers only this idea's `scripts/` and `_shared/*.py`, so a change there would not stale this verdict. Put that file's sha256 in `Params` so that a change re-runs the flow, and record it in the report.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Split poses into train, calibration and test folds, for both the interleaved and cap-holdout splits.
- **Stage 2, Item 2:** Compute the three signals on the calibration fold and fit thresholds with idea 29's `fit_gate.py`.
- **Stage 2, Item 3:** Score the three-tier policy on test views from the sidecar's measured per-view costs, logging the rate of each source.
- **Stage 2, Item 4:** Reported only: run the bunny-trained selector on other meshes' sidecars and log its fallback rate.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: a fold-disjointness check, tier order, and that kNN indexes only the same mesh's training poses.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every seed x split: pooled policy cost / pooled global-best cost on the held-out views <= 0.985, and pooled policy cost / pooled selector-only cost <= 1.0

- **GateSpec:** every seed x split, min 6 units, `ratio_vs_global_best <= 0.985` and `ratio_vs_selector <= 1.0`, baseline: global best entrant (uniform-grid on the bunny).
- **Pre-check (may end the flow with FAIL):** None: idea 46's result decides whether this is worth running.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/40_per_view_selection_with_knn_fallback/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/per_view_selection_with_knn_fallback/`, never under `build/`.

## 6. Dependencies
- Idea 46 built (imports its `selector_core.py`).
- `knn-cg-run-and-validate` should freeze idea 29's gate first, because the owner ranked this idea as dependent on a calibrated signal.

Heavy runs stay deferred under the owner's build-only rule: `per-view-selection-with-knn-fallback-run` in the backlog holds them.

## Re-run 2026-11-07 (passing-ideas review)

Re-run in full (`run_all.bat --force`) after the shared fixes S1-S3 of `.ignore/review/passing_ideas_2026-11-07.md` (exporter near-first hints, the nosp-oracle row status, and global best never nosp-oracle). Gate, thresholds and view counts unchanged. Log: `.ignore/review/reruns_2026-11-07/40_per_view_selection_with_knn_fallback.log`; old verdict: `.ignore/review/old_verdicts_2026-11-07/40_per_view_selection_with_knn_fallback.verdict.json`.

| | verdict | detail |
|---|---|---|
| old | FAIL 0/6 | |
| new | FAIL 0/6 | |
