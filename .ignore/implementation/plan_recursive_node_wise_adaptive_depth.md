# Implementation Plan: Recursive node wise adaptive depth (idea 39, owner label x_2)

**Feature Name:** `recursive-node-wise-adaptive-depth`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `recursive-node-wise-adaptive-depth`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/39_recursive_node_wise_adaptive_depth/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/39_recursive_node_wise_adaptive_depth/`):**
- `scripts/run_flow.py`
- `scripts/train_adaptive_depth.py`
- `scripts/stop_labels.py`
- `configs/budgets.json`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_2):** Add a learned stop criterion to 09. Each node predicts split or stop from a confidence or cost-benefit estimate, with a budget. Compare against fixed-depth 09 at equal total node count. Hold off on 13 until this works.

**Problem.** Idea 09 unrolls to one fixed depth for every node. If some subtrees gain little from a split, spending those nodes elsewhere should lower cost at the same node count.

### 1.1 Premise check (2026-11-02)
- **Idea 07 has no quick result.** Its only verdict is a quick INCOMPLETE, because `nosp_depth_budget_sweep.exe` is missing. It gives no evidence for or against asymmetric depth.
- **Equal node count needs a hard cap.** Idea 09's depth-2 tree is 7 nodes and its depth-3 tree is 15. The adaptive tree gets the same per-view cap, so it cannot win by simply using more nodes.
- Depth-2 / depth-1 cost is 0.593 and improved 180 of 180 views, so stopping early at shallow depth will rarely help. The experiment must allow depth 3 or 4 to have anything to reallocate.

### 1.2 Non-Goals
- No change to idea 09's frozen contract: this idea has its own model and export.
- No work on idea 13 until this has a result.
- No latency target: stop masking is measured and reported only.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 09's recorded full verdict is PASS 3/3, with model / depth-2 heuristic cost 0.9601, 0.9821 and 0.9449 per seed and model / label tree 0.9795, 1.0019 and 0.9640. Its integrity is BROKEN (flow hash), so it does not count until re-run.
- `nosp_hier_datagen --max-depth` can label deeper trees. Idea 09's stored trees reach depth 3 (15 nodes per view).
- `nosp_recursive_eval` has `--levels` but no stop mask, so this idea needs its own scoring path through `nosp_pred_eval` tree mode.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
class AdaptiveStep(nn.Module):
    # h_child = f(h_parent, g_local, v_cam, remaining_nodes)
    def forward(self, h, g, v, budget) -> tuple[Tensor, Tensor, Tensor, Tensor]:
        ...  # h_child, axis_logits, t, stop_logit

def expand(view, step, node_cap: int) -> list[TreeNode]:
    # best-first by stop score; never exceeds node_cap
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Produce stop labels from measured whole-view cost: trace the tree with each subtree collapsed. Per-node costs are never summed (idea 09 CONTRACT).
- **Stage 2, Item 2:** Pre-check: the oracle stop policy against fixed depth at equal node cap. Below 2 % pooled gain the flow ends FAIL "nothing to learn".
- **Stage 2, Item 3:** Train the step with a stop head and a remaining-budget input; expand best-first up to the cap.
- **Stage 2, Item 4:** Score adaptive and fixed-depth trees with `nosp_pred_eval` tree mode at caps of 7 and 15 nodes.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: expansion never exceeds the cap, determinism for a fixed seed, and the ONNX export matches PyTorch to 1e-5.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every seed: pooled adaptive-depth cost / pooled fixed-depth cost at equal total node count on the held-out views <= 0.98

- **GateSpec:** every seed, min 3 units, `ratio_vs_fixed_depth <= 0.98`, baseline: fixed-depth recursive model at the same node cap.
- **Pre-check (may end the flow with FAIL):** Oracle stop policy gain >= 2 % at a node cap of 15.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/39_recursive_node_wise_adaptive_depth/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/recursive_node_wise_adaptive_depth/`, never under `build/`.

## 6. Dependencies
- Re-run idea 09 to confirm the base. Idea 13 stays on hold until this has a result, as the owner proposed.

Heavy runs stay deferred under the owner's build-only rule: `recursive-node-wise-adaptive-depth-run` in the backlog holds them.
