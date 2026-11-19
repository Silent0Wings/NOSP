# Implementation Plan: Frustum cell node wise (idea 52, owner label x_15)

**Feature Name:** `frustum-cell-node-wise`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `frustum-cell-node-wise`); mirrored in `.ignore/todo/todo_spatial_splitting.md`
**Playground:** `playground/52_frustum_cell_node_wise/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/52_frustum_cell_node_wise/`):**
- `scripts/run_flow.py`
- `scripts/train_cell_model.py`
- `cpp/CMakeLists.txt`
- `cpp/src/fcn_cell_depth_sweep.cpp`
- `cpp/tests/test_fcn_cell_depth_sweep.cpp`
**Outside the idea folder (one block, implementation stage only):** root `CMakeLists.txt`: one guarded `option(...)` plus `add_subdirectory(playground/52_frustum_cell_node_wise/cpp)`.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_15):** Apply 09's recursion to frustum cells (12 and 25) so each cell chooses its own split depth.

**Problem.** Ideas 12 and 25 let cells choose among structures from one bucket. Depth was not among the per-cell choices, so this idea tests whether it changes the result.

### 1.1 Premise check (2026-11-02)
- **Both base ideas failed by a wide margin.** Idea 25 scored 0/24, with best W_ray net gain -13.63 % pooled and -7.74 % at its best level, and best W_cull -78.55 % pooled. Per-cell depth must overcome that overhead before it can show a gain, so the oracle pre-check comes first.
- Both verdicts have BROKEN integrity, so the pre-check re-measures here and does not reuse their numbers.

### 1.2 Non-Goals
- No cull workload in the model stage unless the pre-check clears it there.
- No edits to ideas 12 or 25.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 25: FAIL 0/24, restart and duplicate overhead charged. Idea 12: FAIL 0/24.
- `nosp_frustum_cell_layout_tests` covers the cell layout. Idea 13's Phase 2 (algorithm plus depth) has no flow.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```cpp
namespace nosp::spatial::fcn {
struct CellDepthRow { std::uint32_t view, cell; std::uint8_t depth; double composite; };
// Net cost charges rays restarting at slices and objects duplicated across cells.
[[nodiscard]] std::vector<CellDepthRow> SweepCellDepth(const FrustumCellConfig& cfg,
                                                       std::span<const CameraPose> poses);
}
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Sweep split depth per cell with the same overhead charging as ideas 12 and 25.
- **Stage 2, Item 2:** Pre-check: oracle per-cell depth net gain against whole-view. Below 1 % on every configuration, the flow ends FAIL "nothing to learn" before any training.
- **Stage 2, Item 3:** If it clears: pick the configuration on training views, train a recursive per-cell depth model, and score it on held-out views with overhead charged.

### Stage 3: Verification
- **Stage 3, Item 1:** CTest under label `fcn`: overhead charging matches idea 12's kernel on a fixture, and parity with `BruteForceIndex` holds.
- **Stage 3, Item 2:** pytest: configuration is chosen on training views only.
- **Stage 3, Item 3:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 4:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 5:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 6:** C++ tools are offline and add nothing to a query or render loop, so `NOSP_EXPECT_NO_ALLOC` does not apply unless a tool's kernel is later used at runtime. Tests register with CTest under the idea's own label, with no warnings under MSVC `/W4`.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every seed: pooled per-cell model net gain (restart and duplicate overhead charged) over the whole-view tree at equal node count on the held-out views >= 1 %

- **GateSpec:** every seed, min 3 units, `net_gain_pct >= 1`, baseline: whole-view tree of equal node count over the same poses.
- **Pre-check (may end the flow with FAIL):** Oracle per-cell depth net gain >= 1 % on at least one configuration.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/52_frustum_cell_node_wise/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder and the one root `CMakeLists.txt` block, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/frustum_cell_node_wise/`, never under `build/`.

## 6. Dependencies
- Recommended last of all: only the pre-check is cheap, and the base ideas failed.

Heavy runs stay deferred under the owner's build-only rule: `frustum-cell-node-wise-run` in the backlog holds them.
