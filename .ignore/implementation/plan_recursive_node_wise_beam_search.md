# Implementation Plan: Recursive node wise beam search (idea 42, owner label x_5)

**Feature Name:** `recursive-node-wise-beam-search`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `recursive-node-wise-beam-search`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/42_recursive_node_wise_beam_search/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/42_recursive_node_wise_beam_search/`):**
- `scripts/run_flow.py`
- `scripts/beam_expand.py`
- `configs/beam.json`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_5):** Keep the top-k candidate splits per node and choose the best full tree by total cost. This replaces greedy choices.

**Problem.** Greedy prediction cannot trade a slightly worse root for much better children. Beam search measures whether that trade exists.

### 1.1 Premise check (2026-11-02)
- **Choosing by total cost means tracing every candidate tree.** With k = 3 at depth 2 that is up to 27 full traces per view, so the measured-cost arm cannot run per frame. The plan reports trees traced per view next to the gate.
- Idea 09's label trees are greedy too (model / label 0.964-1.002), so a beam can also improve the labels. That would be a follow-up with its own gate.

### 1.2 Non-Goals
- No per-frame claim for the measured arm.
- No retraining on beam-improved labels in v1.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 09's recorded full verdict is PASS 3/3, with model / depth-2 heuristic cost 0.9601, 0.9821 and 0.9449 per seed and model / label tree 0.9795, 1.0019 and 0.9640. Its integrity is BROKEN (flow hash), so it does not count until re-run.
- `nosp_pred_eval` tree mode scores an explicit tree; `nosp_recursive_eval` scores only the model's own greedy tree.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
def beam_trees(view, step_onnx: Path, k: int, levels: int) -> Iterator[Tree]: ...
def best_by_measured_cost(view, trees) -> tuple[Tree, float, int]:  # traces each
def best_by_model_score(trees) -> Tree: ...
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Train the control with idea 09's recipe, one model per seed.
- **Stage 2, Item 2:** Expand the top-k splits per node for k in {2, 3} at depth 2, with the same pruning for every view.
- **Stage 2, Item 3:** Score arm B1 (measured-cost choice), arm B2 (model-score choice) and the greedy control with one tool.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: k = 1 reproduces the greedy tree exactly, and the candidate count matches the declared formula.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every seed: pooled B1 (beam, k = 3, chosen by measured cost) cost / pooled greedy model cost on the held-out views <= 0.98

- **GateSpec:** every seed, min 3 units, `ratio_vs_greedy <= 0.98`, baseline: idea 09's greedy tree from the same model.
- **Pre-check (may end the flow with FAIL):** None: B1 contains the greedy tree, so it cannot lose. That nesting is why the threshold must be a real margin (expect a REVIEW flag).
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/42_recursive_node_wise_beam_search/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/recursive_node_wise_beam_search/`, never under `build/`.

## 6. Dependencies
- Re-run idea 09 to confirm the base.

Heavy runs stay deferred under the owner's build-only rule: `recursive-node-wise-beam-search-run` in the backlog holds them.
