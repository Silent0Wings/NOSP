# Implementation Plan: Per view selection top k rerank (idea 44, owner label x_7)

**Feature Name:** `per-view-selection-top-k-rerank`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `per-view-selection-top-k-rerank`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/44_per_view_selection_top_k_rerank/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/44_per_view_selection_top_k_rerank/`):**
- `scripts/run_flow.py`
- `scripts/rerank_policy.py`
- `configs/rerank.json`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_7):** The 14 selector proposes the top 3 structures, a cheap cost estimate scores each, and the best one wins.

**Problem.** A selector's mistakes are often near-misses between its top choices. A cheap measurement could fix those if it costs less than it saves.

### 1.1 Premise check (2026-11-02)
- No trained idea-14 selector exists. Idea 14 only measures; the predictor is the open sub-task `structure-class-model`, which idea 46 builds.
- **No cheap estimate exists yet, and the obvious one may cost more than the gain.** `nosp_structsel` clamps `--rays` to at least 8, so a small trace is 64 rays per structure. Against 4096 rays per view, tracing 3 structures on every view is about 4.7 % of a full trace (assuming cost scales with ray count, not measured), which is more than the 4.369 % oracle gain. On that estimate, reranking every view would not pay. The plan reranks only when the selector's margin is low, or once every N frames, with k = 2 as an arm.
- This means the idea is not as cheap as the backlog proposal assumed. It needs idea 46 first.

### 1.2 Non-Goals
- No use of idea 51's surrogate in the gate; it may be added later as a reported arm.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 14's recorded full verdict is PASS 9/11, but its gate only checks that entrants ran. Measured on the bunny: uniform-grid wins 50.38 % of views, flatbvh-sah 28.48 %, tinybvh 21.02 %, bvh-index 0.12 %, and nosp-oracle 0 %. View-dependence index 0.4962, per-view oracle gain 4.369 % over the global best (uniform-grid). Its integrity is BROKEN (shared hash).
- The `.nospstruct` sidecar stores measured per-view costs, which `nosp_struct_schema.py` reads. `nosp_structsel --rays` provides real low-ray measurements.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
@dataclass(frozen=True)
class RerankConfig:
    k: int                # 2 or 3
    margin_threshold: float  # rerank only below this selector margin
    every_n: int          # 1 = eligible on every view

def net_cost(view, choice, estimate_tests: int) -> float:
    # measured cost + charged estimate tests, same composite units
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.
- **Stage 1, Item 4: Pin the import.** This flow imports `playground/46_per_view_selection_regret_loss/scripts/selector_core.py`. The flow hash covers only this idea's `scripts/` and `_shared/*.py`, so a change there would not stale this verdict. Put that file's sha256 in `Params` so that a change re-runs the flow, and record it in the report.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Produce a second sidecar with `nosp_structsel --rays 8` on the same poses, a real low-ray measurement.
- **Stage 2, Item 2:** Tune the margin threshold on a calibration fold only, charging estimate node and triangle tests with the same Ct and Ci.
- **Stage 2, Item 3:** Score top-1 and rerank arms on test views from the full-ray sidecar, plus the charged estimate.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: the charge is applied for every reranked view, and k = 1 equals the top-1 selector.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every seed x split: pooled net rerank cost (estimate rays charged) / pooled global-best cost on the held-out views <= 0.985, and pooled net rerank cost / pooled top-1 selector cost <= 1.0

- **GateSpec:** every seed x split, min 6 units, `net_ratio_vs_global_best <= 0.985` and `net_ratio_vs_top1 <= 1.0`, baseline: global best entrant and the top-1 selector.
- **Pre-check (may end the flow with FAIL):** If charged oracle rerank (perfect choice, estimate charged) cannot reach 0.985, the flow ends FAIL.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/44_per_view_selection_top_k_rerank/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/per_view_selection_top_k_rerank/`, never under `build/`.

## 6. Dependencies
- Idea 46 built (imports `selector_core.py`).

Heavy runs stay deferred under the owner's build-only rule: `per-view-selection-top-k-rerank-run` in the backlog holds them.

## Re-run 2026-11-07 (passing-ideas review)

Re-run in full (`run_all.bat --force`) after the shared fixes S1-S3 of `.ignore/review/passing_ideas_2026-11-07.md` (exporter near-first hints, the nosp-oracle row status, and global best never nosp-oracle). Gate, thresholds and view counts unchanged. Log: `.ignore/review/reruns_2026-11-07/44_per_view_selection_top_k_rerank.log`; old verdict: `.ignore/review/old_verdicts_2026-11-07/44_per_view_selection_top_k_rerank.verdict.json`.

| | verdict | detail |
|---|---|---|
| old | FAIL 0/6 | |
| new | FAIL | stopped at the pre-check: on cap_holdout no arm reaches 0.985 of the global best even with a perfect choice |
