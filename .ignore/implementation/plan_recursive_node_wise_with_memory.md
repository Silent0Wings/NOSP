# Implementation Plan: Recursive node wise with memory (idea 41, owner label x_4)

**Feature Name:** `recursive-node-wise-with-memory`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `recursive-node-wise-with-memory`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/41_recursive_node_wise_with_memory/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/41_recursive_node_wise_with_memory/`):**
- `scripts/run_flow.py`
- `scripts/train_memory.py`
- `scripts/residual_features.py`
- `configs/arms.json`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_4):** Each node receives its parent's prediction and residual error as input, so deeper nodes correct upstream mistakes.

**Problem.** A depth-3 tree built autoregressively can inherit a poor split from its parent. Explicit inputs may let children compensate for it.

### 1.1 Premise check (2026-11-02)
- **Idea 09 already has memory.** Its step is `h_child = f(h_parent, g_local, v_cam)` with a 64-dimensional hidden state, so the question is whether explicit inputs add anything beyond that state.
- **The true residual error is not available at inference.** Measuring it means tracing rays per node. This plan uses a residual computed from geometry, and reports the measured-residual arm only as an upper bound.
- **Headroom is small.** Model / label-tree cost is already 0.964-1.002 at depth 2, so the threshold here is 1 %, and depth 3 is required to give memory more than one level to act on.

### 1.2 Non-Goals
- No change to idea 09's contract or graph.
- The measured-residual arm is not deployable and cannot pass the gate.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 09's recorded full verdict is PASS 3/3, with model / depth-2 heuristic cost 0.9601, 0.9821 and 0.9449 per seed and model / label tree 0.9795, 1.0019 and 0.9640. Its integrity is BROKEN (flow hash), so it does not count until re-run.
- `nosp_recursive_eval` supports `--levels`, and idea 09's stored trees reach depth 3.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
def geometric_residual(parent_node, left_tris, right_tris) -> np.ndarray:
    # count imbalance, SAH-proxy of the applied split; no ray tracing

class MemoryStep(nn.Module):
    def forward(self, h, g, v, parent_pred, residual): ...  # 09's heads
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Build arms M0 (hidden state only), M1 (+ parent prediction), M2 (+ geometric residual) and M3 (+ measured residual, upper bound).
- **Stage 2, Item 2:** Train on predicted parents, using scheduled sampling, so inputs match autoregressive inference.
- **Stage 2, Item 3:** Score every arm at depth 3 with one scoring tool; M0 is retrained here as the control.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: residual features use only data available at inference, and training features match inference features for the same tree.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every seed: pooled M2 (parent prediction + geometric residual) cost / pooled M0 (hidden state only) cost at depth 3 on the held-out views <= 0.99

- **GateSpec:** every seed, min 3 units, `ratio_vs_hidden_only <= 0.99`, baseline: idea 09's architecture, retrained at depth 3.
- **Pre-check (may end the flow with FAIL):** If M3 (measured residual) does not reach 0.99, the flow ends FAIL, because no deployable arm can do better than the upper bound.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/41_recursive_node_wise_with_memory/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/recursive_node_wise_with_memory/`, never under `build/`.

## 6. Dependencies
- Re-run idea 09 to confirm the base.

Heavy runs stay deferred under the owner's build-only rule: `recursive-node-wise-with-memory-run` in the backlog holds them.
