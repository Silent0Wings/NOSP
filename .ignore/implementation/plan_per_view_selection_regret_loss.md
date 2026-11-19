# Implementation Plan: Per view selection regret loss (idea 46, owner label x_9)

**Feature Name:** `per-view-selection-regret-loss`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `per-view-selection-regret-loss`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/46_per_view_selection_regret_loss/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/46_per_view_selection_regret_loss/`):**
- `scripts/run_flow.py`
- `scripts/selector_core.py`
- `scripts/train_selector.py`
- `tests/test_selector_core.py`
- `configs/selector.json`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_9):** Train 14 on regret, meaning cost versus the best structure, not on classification accuracy. Near-ties then stop counting as errors.

**Problem.** Classification accuracy treats a near-tie as a full error and a costly miss the same way. Selection quality is about cost, so the loss should be too.

### 1.1 Premise check (2026-11-02)
- No trained idea-14 selector exists. Idea 14 only measures; the predictor is the open sub-task `structure-class-model`, which idea 46 builds. This idea therefore carries the whole selector, and is more than a one-line loss change.
- **The available gain is small and has a price.** The measured oracle gain is 4.369 % over uniform-grid on the bunny. The gate asks for about a third of it (1.5 %). Keeping several structures resident costs memory and build time, and inference costs time; both are reported, and neither is in the composite.
- Means are heavy-tailed across shells (flatbvh-sah mean 57860, median 23835), so per-shell results are reported next to the pooled gate.

### 1.2 Non-Goals
- No runtime switching: idea 45 tests that.
- No other meshes in the gate; bunny first.
- Model 4 of `partitioner-gradient` stays separate.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 14's recorded full verdict is PASS 9/11, but its gate only checks that entrants ran. Measured on the bunny: uniform-grid wins 50.38 % of views, flatbvh-sah 28.48 %, tinybvh 21.02 %, bvh-index 0.12 %, and nosp-oracle 0 %. View-dependence index 0.4962, per-view oracle gain 4.369 % over the global best (uniform-grid). Its integrity is BROKEN (shared hash).
- `nosp_struct_schema.py` reads the sidecar, including per-entrant `composite` and `status`, `winner` and `marginPct`. No training code exists for it.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
ENTRANTS = ("flatbvh-sah", "uniform-grid", "tinybvh", "bvh-index")  # those that win views

def regret_loss(logits: Tensor, costs: Tensor) -> Tensor:
    # sum_e p(e) * (cost_e / min_cost - 1), per view
def ce_loss(logits: Tensor, winner: Tensor) -> Tensor: ...
class StructureSelector(nn.Module): ...  # pose encoding -> entrant logits
def evaluate(selector, poses, sidecar) -> dict: ...  # the model's choice -> measured cost
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Generate poses with `nosp_datagen --dump-poses`, then the sidecar with `nosp_structsel`, as idea 14 does.
- **Stage 2, Item 2:** Split by interleaved and cap-holdout, sharing the fold definitions with idea 14's poses.
- **Stage 2, Item 3:** Train the CE and regret arms per seed, and export to ONNX.
- **Stage 2, Item 4:** Score each arm's actual choices against the measured sidecar costs, with per-shell breakdown and inference latency.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: the regret loss is zero at the best entrant, a near-tie costs less than a large miss, and non-Ok entrants are masked.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every seed x split: pooled regret-arm cost / pooled global-best cost on the held-out views <= 0.985, and pooled regret-arm cost / pooled CE-arm cost <= 1.0

- **GateSpec:** every seed x split, min 6 units, `ratio_vs_global_best <= 0.985` and `ratio_vs_ce <= 1.0`, baseline: global best entrant (uniform-grid on the bunny).
- **Pre-check (may end the flow with FAIL):** Idea 14's own threshold: below a view-dependence index of 0.05 no selector is opened.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/46_per_view_selection_regret_loss/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/per_view_selection_regret_loss/`, never under `build/`.

## 6. Dependencies
- Sidecar from `nosp_structsel` (generated by this flow, because idea 14's verdict is BROKEN).
- Takes over the open sub-task `structure-class-model`.

Heavy runs stay deferred under the owner's build-only rule: `per-view-selection-regret-loss-run` in the backlog holds them.

## Re-run 2026-11-07 (passing-ideas review)

Re-run in full (`run_all.bat --force`) after the shared fixes S1-S3 of `.ignore/review/passing_ideas_2026-11-07.md` (exporter near-first hints, the nosp-oracle row status, and global best never nosp-oracle). Gate, thresholds and view counts unchanged. Log: `.ignore/review/reruns_2026-11-07/46_per_view_selection_regret_loss.log`; old verdict: `.ignore/review/old_verdicts_2026-11-07/46_per_view_selection_regret_loss.verdict.json`.

| | verdict | detail |
|---|---|---|
| old | FAIL 0/6 | |
| new | FAIL 0/6 | |
