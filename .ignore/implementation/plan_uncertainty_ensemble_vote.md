# Implementation Plan: Uncertainty ensemble vote (idea 54, owner label x_17)

**Feature Name:** `uncertainty-ensemble-vote`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `uncertainty-ensemble-vote`); mirrored in `.ignore/todo/todo_models_ml.md`
**Playground:** `playground/54_uncertainty_ensemble_vote/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/54_uncertainty_ensemble_vote/`):**
- `scripts/run_flow.py`
- `scripts/vote_tree.py`
- `cpp/CMakeLists.txt`
- `cpp/src/uev_node_sweep.cpp`
- `configs/ensembles.json`
**Outside the idea folder (one block, implementation stage only):** root `CMakeLists.txt`: one guarded `option(...)` plus `add_subdirectory(playground/54_uncertainty_ensemble_vote/cpp)`.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_17):** Run 3 to 5 small 09 predictors and take the majority split. High disagreement triggers the exact solver. This reuses the idea from 24 (ensemble), but at node level.

**Problem.** Idea 09's per-seed ratios span 0.945 to 0.982, so initialization matters. A vote could reduce that spread, and disagreement could show where a model is unsure.

### 1.1 Premise check (2026-11-02)
- **Inference is already over budget.** Idea 09's p99 was 1080 µs at the last full run, not on AC power, and three members would multiply it unless batched. Latency is reported next to the gate.
- **Idea 24 is mixed evidence.** Averaging helped three of four ensembles and failed on the fourth (cap eta 0.39), and its integrity is BROKEN.
- **Members must share the voted parent.** Autoregressive inference means each level's vote must feed the next level, so members cannot just run independently and be merged at the end.

### 1.2 Non-Goals
- No per-frame claim for the exact sweep.
- No edit to idea 09.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 09's recorded full verdict is PASS 3/3, with model / depth-2 heuristic cost 0.9601, 0.9821 and 0.9449 per seed and model / label tree 0.9795, 1.0019 and 0.9640. Its integrity is BROKEN (flow hash), so it does not count until re-run.
- Idea 24's `run_flow.py` shows an ensemble declaration. `nosp_hier_datagen` holds the node-level labeler that defines the exact sweep.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
def vote_level(members, h: list[Tensor], g, v) -> tuple[Tensor, Tensor, Tensor]:
    # axis (majority), t (mean of agreeing members), disagreement in [0, 1]
def build_tree(view, members, threshold: float, sweep) -> tuple[Tree, int]:
    # int = nodes sent to the exact sweep
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Train 9 seeds, forming 3 disjoint ensembles of 3 members.
- **Stage 2, Item 2:** Build trees level by level with the shared voted parent.
- **Stage 2, Item 3:** Calibrate the disagreement threshold on a calibration fold.
- **Stage 2, Item 4:** Score single-member, vote-only and vote-plus-sweep arms with one tool, recording the sweep rate and latency.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: one member reproduces the single model's tree, and tie-breaking is deterministic.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** C++ tools are offline and add nothing to a query or render loop, so `NOSP_EXPECT_NO_ALLOC` does not apply unless a tool's kernel is later used at runtime. Tests register with CTest under the idea's own label, with no warnings under MSVC `/W4`.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every ensemble: pooled vote-plus-sweep cost / pooled mean member cost on the held-out views <= 0.99, pooled vote-plus-sweep cost / pooled depth-2 heuristic cost < 1.0, and exact-sweep rate <= 0.2 of nodes

- **GateSpec:** every ensemble, min 3 units, `ratio_vs_members <= 0.99`, `ratio_vs_heuristic < 1.0` and `sweep_rate <= 0.2`, baseline: the ensemble's own members, scored singly.
- **Pre-check (may end the flow with FAIL):** None.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/54_uncertainty_ensemble_vote/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder and the one root `CMakeLists.txt` block, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/uncertainty_ensemble_vote/`, never under `build/`.

## 6. Dependencies
- Re-run idea 09 to confirm the base.

Heavy runs stay deferred under the owner's build-only rule: `uncertainty-ensemble-vote-run` in the backlog holds them.
