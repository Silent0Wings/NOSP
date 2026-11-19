# Implementation Plan: Recursive node wise with view selection (idea 38, owner label x_1)

**Feature Name:** `recursive-node-wise-with-view-selection`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `recursive-node-wise-with-view-selection`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/38_recursive_node_wise_with_view_selection/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/38_recursive_node_wise_with_view_selection/`):**
- `scripts/run_flow.py`
- `scripts/family_selector.py`
- `scripts/train_family_recursive.py`
- `configs/families.json`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_1):** Combine 09 and 14: pick a structure family per view, then run the 09 recursive predictor only inside that family. Ablation: select-then-recurse against recurse-with-family-as-a-feature.

**Problem.** Idea 09 predicts axis-aligned splits for every view. Ideas 03, 04 and 05 offer other split families, but idea 06 failed when each node chose freely among all five. This idea tests a narrower choice: one family per view, then recursion inside it.

### 1.1 Premise check (2026-11-02)
- **"Structure family, as 14 does" does not map directly.** Idea 14 chooses among whole structures (uniform-grid, flatbvh-sah, tinybvh), and idea 09 only predicts `(axis, t)` inside a binary tree. A uniform grid has no recursive split to predict. This plan therefore uses the **split families** from idea 06, the only reading where recursion inside a family is defined. Using idea 14's entrants would be a different idea.
- Ideas 02-05 measured less than 1 % root-plane headroom over SAH on the bunny, and idea 06 is FAIL 0/6 ("model not cheaper than the best fixed tree"). The pre-check can therefore end this idea early.

### 1.2 Non-Goals
- No choice among idea 14's whole structures.
- No free-oriented family in v1: it needs a 21-way normal head, which would change more than one thing at a time.
- No per-node family choice: that is idea 06.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 09's recorded full verdict is PASS 3/3, with model / depth-2 heuristic cost 0.9601, 0.9821 and 0.9449 per seed and model / label tree 0.9795, 1.0019 and 0.9640. Its integrity is BROKEN (flow hash), so it does not count until re-run.
- Idea 14's recorded full verdict is PASS 9/11, but its gate only checks that entrants ran. Measured on the bunny: uniform-grid wins 50.38 % of views, flatbvh-sah 28.48 %, tinybvh 21.02 %, bvh-index 0.12 %, and nosp-oracle 0 %. View-dependence index 0.4962, per-view oracle gain 4.369 % over the global best (uniform-grid). Its integrity is BROKEN (shared hash).
- `nosp_hier_datagen --families` already labels family-restricted trees, and `nosp_pred_eval` tree mode already builds and traces any family-parameterised tree (idea 06's flow). `nosp_recursive_eval` is axis-only.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
@dataclass(frozen=True)
class FamilyArm:
    name: str                # "A0_axis" | "A1_select_recurse" | "A2_family_feature"
    families: tuple[str, ...]  # subset of ("axis", "camera_frame", "pca", "view_depth")

def select_family(pose: np.ndarray, selector_onnx: Path) -> int: ...
def predict_tree(pose, family: int, step_onnx: Path, levels: int) -> list[TreeNode]: ...
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Label one `.hier` per family with `nosp_hier_datagen --families <one>` on the same poses and rays.
- **Stage 2, Item 2:** Pre-check: on training views, compare the best single-family label tree per view against the axis-only label tree. Below 2 % pooled gain the flow ends FAIL "nothing to learn" (rule 4).
- **Stage 2, Item 3:** Train the view classifier on the measured best family, then one recursive model per family, plus the single model of arm A2.
- **Stage 2, Item 4:** Score arms A0, A1 and A2 with `nosp_pred_eval` tree mode. A0 is scored by that same tool, because `nosp_recursive_eval` measures truncated trees and its numbers are not comparable.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: arm definitions, family one-hot order, and that A1 never emits a node outside the selected family.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every seed: pooled A1 (select then recurse) cost / pooled A0 (axis-only recursive) cost on the held-out views <= 0.98

- **GateSpec:** every seed, min 3 units, `ratio_vs_axis_recursive <= 0.98`, baseline: axis-only recursive model scored by the same tool.
- **Pre-check (may end the flow with FAIL):** Label-tree oracle gain of per-view family choice >= 2 % on training views.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/38_recursive_node_wise_with_view_selection/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/recursive_node_wise_with_view_selection/`, never under `build/`.

## 6. Dependencies
- Re-run idea 09 (`rerun-broken-verdicts`) to confirm the control's direction. The flow retrains its own control, so it does not read idea 09's outputs.

Heavy runs stay deferred under the owner's build-only rule: `recursive-node-wise-with-view-selection-run` in the backlog holds them.
