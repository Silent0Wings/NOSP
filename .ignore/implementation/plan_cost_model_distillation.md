# Implementation Plan: Cost model distillation (idea 51, owner label x_14)

**Feature Name:** `cost-model-distillation`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `cost-model-distillation`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/51_cost_model_distillation/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/51_cost_model_distillation/`):**
- `scripts/run_flow.py`
- `scripts/train_surrogate.py`
- `scripts/rank_candidates.py`
- `configs/surrogate.json`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_14):** Distill the expensive exact-depth cost (25) into a small network, then use it as a fast scorer inside 09 and 14.

**Problem.** Scoring a candidate means building a tree and tracing rays, which limits how many candidates can be tried. A fast scorer could widen that search.

### 1.1 Premise check (2026-11-02)
- **Idea 25 is not an expensive cost function.** It is idea 12 with tighter depth slices, and it failed at 0/24. What is expensive across the repo is the build-and-trace measurement, so that is what this plan distills, using costs already measured in `.nospds` candidate vectors and `.nospstruct` sidecars.
- **Rule 9 limits how it can be used.** Surrogate output standing in for a measurement is forbidden, so every reported number is a real trace of the surrogate's pick.
- Using it inside ideas 09 or 14 is left to those ideas' follow-ups, since other ideas stay unchanged.

### 1.2 Non-Goals
- No surrogate number in any gate, report or verdict as a cost.
- No edits to ideas 09, 14 or 25.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 14's recorded full verdict is PASS 9/11, but its gate only checks that entrants ran. Measured on the bunny: uniform-grid wins 50.38 % of views, flatbvh-sah 28.48 %, tinybvh 21.02 %, bvh-index 0.12 %, and nosp-oracle 0 %. View-dependence index 0.4962, per-view oracle gain 4.369 % over the global best (uniform-grid). Its integrity is BROKEN (shared hash).
- Datasets in `playground/_cache/datasets/` hold measured per-candidate costs per view. `nosp_eval` re-measures a predicted plane.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
class CostSurrogate(nn.Module):
    def forward(self, pose_enc: Tensor, candidate_id: Tensor) -> Tensor: ...  # log relative cost

def pick(pose, surrogate, candidates) -> int: ...   # the only output that leaves this module
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Train on measured candidate costs from training views, predicting log relative cost per view.
- **Stage 2, Item 2:** Pick each held-out view's candidate, then rebuild and trace it with `nosp_eval`.
- **Stage 2, Item 3:** Train a direct classifier of equal size as the control, and score it the same way.
- **Stage 2, Item 4:** Time scoring per candidate against build-and-trace, under `playground/run_measured.bat`.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: the module exposes picks only, and a lint-style test confirms that no surrogate value is written to report rows.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every seed x split: pooled eta of the surrogate's measured picks on the held-out views >= 0.5, and surrogate scoring is at least 100 times faster per candidate than build-and-trace

- **GateSpec:** every seed x split, min 6 units, `eta_pooled >= 0.5` and `speedup >= 100`, baseline: best constant (eta 0) and per-view oracle (eta 1); direct classifier reported.
- **Pre-check (may end the flow with FAIL):** None.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/51_cost_model_distillation/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/cost_model_distillation/`, never under `build/`.

## 6. Dependencies
- Timing needs a quiet machine (`hardware-environment-preflight`).

Heavy runs stay deferred under the owner's build-only rule: `cost-model-distillation-run` in the backlog holds them.
