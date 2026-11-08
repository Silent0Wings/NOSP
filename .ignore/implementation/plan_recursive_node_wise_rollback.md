# Implementation Plan: Recursive node wise rollback (idea 43, owner label x_6)

**Feature Name:** `recursive-node-wise-rollback`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `recursive-node-wise-rollback`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/43_recursive_node_wise_rollback/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/43_recursive_node_wise_rollback/`):**
- `scripts/run_flow.py`
- `scripts/rollback_oracle.py`
- `scripts/train_rollback.py`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_6):** If a child's cost is worse than its parent's, discard the split and keep the parent as a leaf.

**Problem.** A predicted split can be worse than no split, and idea 09 has no way to undo one.

### 1.1 Premise check (2026-11-02)
- **Rollback may almost never fire.** Depth-2 / depth-1 cost is 0.593 and improved 180 of 180 held-out views, so splits at shallow depth nearly always pay. The pre-check measures this before anything is trained, and depth 3 is included because that is where it is most likely to fire.
- **"Child cost versus parent cost" must be a whole-view measure.** Idea 09's contract forbids summing per-node costs, so each test retraces the view with that subtree collapsed.

### 1.2 Non-Goals
- No per-frame tracing: the oracle arm is offline only.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 09's recorded full verdict is PASS 3/3, with model / depth-2 heuristic cost 0.9601, 0.9821 and 0.9449 per seed and model / label tree 0.9795, 1.0019 and 0.9640. Its integrity is BROKEN (flow hash), so it does not count until re-run.
- `nosp_recursive_eval` reports depth-2 and depth-1 cost for the whole tree only; there is no per-node rollback data yet.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
def collapse(tree: Tree, node: int) -> Tree: ...
def rollback_oracle(view, tree) -> tuple[Tree, list[int]]:
    # deepest first; keep a collapse only if measured whole-view cost falls
class RollbackHead(nn.Module): ...  # P(collapse | h, g_local, v_cam)
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Trace each internal node's collapsed tree on training views and record the firing rate and oracle gain.
- **Stage 2, Item 2:** Pre-check: below a 5 % firing rate or 1 % oracle gain the flow ends FAIL "nothing to learn".
- **Stage 2, Item 3:** Train the rollback head from the oracle's decisions on training views.
- **Stage 2, Item 4:** Score control, oracle and learned-rollback arms at depth 3 on held-out views.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: `collapse` conserves triangles, and rollback of an empty set returns the same tree bit for bit.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every seed: pooled learned-rollback cost / pooled no-rollback cost at depth 3 on the held-out views <= 0.99

- **GateSpec:** every seed, min 3 units, `ratio_vs_no_rollback <= 0.99`, baseline: the same model's tree with no rollback.
- **Pre-check (may end the flow with FAIL):** Firing rate >= 5 % of internal nodes and oracle gain >= 1 % on training views.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/43_recursive_node_wise_rollback/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/recursive_node_wise_rollback/`, never under `build/`.

## 6. Dependencies
- Re-run idea 09 to confirm the base.

Heavy runs stay deferred under the owner's build-only rule: `recursive-node-wise-rollback-run` in the backlog holds them.

## Re-run 2026-11-07 (passing-ideas review)

Bug 43-2 of `.ignore/review/passing_ideas_2026-11-07.md`: the base model trained 60 epochs, not idea 09's 120. Fixed in commit 65042951 (`scripts/run_flow.py` full `epochs=120`, test `test_the_base_model_trains_with_the_controls_settings`), then re-run in full (`run_all.bat --force`, log `.ignore/review/reruns_2026-11-07/43_recursive_node_wise_rollback.full.log`). The gate and view counts are unchanged.

| | verdict | learned / no-rollback (1337, 7, 42), gate ≤ 0.99 |
|---|---|---|
| old | PASS 3/3 | 0.97009, 0.97272, 0.97074 |
| new | PASS 3/3 | 0.97557, 0.97659, 0.97911 |

The confirmation idea 60 (`playground/60_rollback_vs_sah/`, baseline = SAH, 1024 / 256 views) **FAILED 0/3**: learned / SAH 1.00000, 0.99969, 0.99986 against ≤ 0.99. SAH / no-rollback alone is 0.97502, 0.97692, 0.97339, so idea 43's margin is the fixed collapse-to-SAH rule, not the learned head.

