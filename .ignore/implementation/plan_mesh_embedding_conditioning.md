# Implementation Plan: Mesh embedding conditioning (idea 49, owner label x_12)

**Feature Name:** `mesh-embedding-conditioning`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `mesh-embedding-conditioning`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/49_mesh_embedding_conditioning/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/49_mesh_embedding_conditioning/`):**
- `scripts/run_flow.py`
- `scripts/train_conditioned.py`
- `configs/descriptors.json`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_12):** Condition the predictor on a small learned or hand-built mesh descriptor, such as a bounding-box ratio or triangle-density histogram. This targets the cross-mesh failures (17, 31).

**Problem.** Ideas 17 and 31 failed on unseen meshes. A descriptor might help, but only if the base model has a chance on those meshes.

### 1.1 Premise check (2026-11-02)
- **Idea 17 already is this idea, for a root predictor, and failed.** It concatenated geometry descriptors to the viewpoint and scored LOMO eta_pooled -4.08 and cost ratio 1.19, 0/5 folds. Repeating that would add nothing. What is new here is the base: idea 09's node model already receives `g_local`, which may transfer better.
- **Five meshes give four training meshes per fold**, too few to learn an embedding. v1 uses hand-built descriptors only. A learned embedding needs more meshes, such as procedural variants of the training meshes, and is a follow-up.
- **Order is reversed from the proposal.** This idea's control is idea 50's result, so idea 50 runs first.

### 1.2 Non-Goals
- No learned embedding in v1.
- No root-only predictor: idea 17 covered that.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 17: FAIL 0/1, eta_pooled -4.08, cost ratio 1.19, integrity BROKEN. Idea 31: FAIL 0/5, cost ratio 1.74, integrity BROKEN.
- Idea 09's recorded full verdict is PASS 3/3, with model / depth-2 heuristic cost 0.9601, 0.9821 and 0.9449 per seed and model / label tree 0.9795, 1.0019 and 0.9640. Its integrity is BROKEN (flow hash), so it does not count until re-run.
- `geometry_descriptors` (imported by idea 17) already computes descriptors.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
class ConditionedStep(nn.Module):
    def forward(self, h, g_local, v_cam, mesh_descriptor): ...  # 09's heads
def descriptor(mesh_path: Path) -> np.ndarray: ...  # from geometry_descriptors
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.
- **Stage 1, Item 4: Pin the import.** This flow imports `playground/50_leave_one_mesh_out_protocol/scripts/lomo_protocol.py`. The flow hash covers only this idea's `scripts/` and `_shared/*.py`, so a change there would not stale this verdict. Put that file's sha256 in `Params` so that a change re-runs the flow, and record it in the report.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Reuse idea 50's folds and its no-descriptor arm definition.
- **Stage 2, Item 2:** Normalize descriptors using training meshes only, per fold.
- **Stage 2, Item 3:** Train the conditioned arm per fold and seed, and score it on the held-out mesh.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: normalization uses no statistic from the held-out mesh, and fold assignment matches idea 50's.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every held-out mesh: pooled conditioned-model cost / pooled depth-2 heuristic cost < 1.0, and pooled over all folds conditioned-model cost / no-descriptor cost <= 0.99

- **GateSpec:** every held-out mesh, min 5 units, `ratio_vs_heuristic < 1.0` and `ratio_vs_no_descriptor <= 0.99`, baseline: the same recursive model with no descriptor, on the same folds.
- **Pre-check (may end the flow with FAIL):** None: idea 50's result is the control.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/49_mesh_embedding_conditioning/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/mesh_embedding_conditioning/`, never under `build/`.

## 6. Dependencies
- Idea 50 built and run (imports `lomo_protocol.py`).

Heavy runs stay deferred under the owner's build-only rule: `mesh-embedding-conditioning-run` in the backlog holds them.
