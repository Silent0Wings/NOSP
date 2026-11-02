# Implementation Plan: Leave one mesh out protocol (idea 50, owner label x_13)

**Feature Name:** `leave-one-mesh-out-protocol`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `leave-one-mesh-out-protocol`); mirrored in `.ignore/todo/todo_benchmarking.md`
**Playground:** `playground/50_leave_one_mesh_out_protocol/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/50_leave_one_mesh_out_protocol/`):**
- `scripts/run_flow.py`
- `scripts/lomo_protocol.py`
- `tests/test_lomo_protocol.py`
- `configs/meshes.json`
**Outside the idea folder:** nothing.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_13):** Make leave-one-mesh-out the standard evaluation for every new idea. It is a benchmark change, not a model change, but it shows which passes are real.

**Problem.** Every recorded PASS so far is on the mesh it was trained on. Nothing shows whether idea 09's small gain transfers.

### 1.1 Premise check (2026-11-02)
- **"Standard for every idea" cannot be done from this folder alone.** Changing `_shared/` stales every verdict and breaks the isolation rule. This idea provides the harness inside its own folder. Ideas 38-55 import it. Making it a binding rule is an owner decision.
- **Ideas 17 and 31 already use this protocol**, on other models. What is new is a reusable harness and its first use on a model that passed.

### 1.2 Non-Goals
- No retrofit of ideas 01-37.
- No edits to `_shared/` or `PLAYGROUND_RULES.md`.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 09's recorded full verdict is PASS 3/3, with model / depth-2 heuristic cost 0.9601, 0.9821 and 0.9449 per seed and model / label tree 0.9795, 1.0019 and 0.9640. Its integrity is BROKEN (flow hash), so it does not count until re-run.
- Idea 17's `CANONICAL_MESHES` names the five meshes. `nosp_hier_datagen --mesh` and `nosp_recursive_eval --mesh` accept any mesh.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
@dataclass(frozen=True)
class Fold:
    held_out: str
    train: tuple[str, ...]

def folds(meshes: Sequence[str]) -> list[Fold]: ...      # asserts disjointness
def assert_no_mesh_leak(fold: Fold, dataset_manifest: dict) -> None: ...
def row(fold: Fold, seed: int, cost: float, baseline: float) -> dict: ...
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Label each of the five meshes with `nosp_hier_datagen`, keeping the view and ray counts the same.
- **Stage 2, Item 2:** Train idea 09's recipe per fold and seed on the four training meshes.
- **Stage 2, Item 3:** Score each model on its held-out mesh with `nosp_recursive_eval`, using that mesh's heuristic as the baseline.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: folds are disjoint, a leaked mesh raises an error, and rows carry mesh, seed and baseline.
- **Stage 3, Item 2:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 3:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 4:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 5:** Python only: no query or render loop changes, so `NOSP_EXPECT_NO_ALLOC` and new CTest targets do not apply. Tests live in `tests/` in the idea folder.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every held-out mesh x seed: pooled depth-2 model cost / pooled depth-2 heuristic cost on the held-out mesh < 1.0

- **GateSpec:** every held-out mesh x seed, min 15 units, `ratio_vs_heuristic < 1.0`, baseline: the longest-axis heuristic on the same held-out mesh.
- **Pre-check (may end the flow with FAIL):** None: a FAIL here is the useful finding.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/50_leave_one_mesh_out_protocol/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/leave_one_mesh_out_protocol/`, never under `build/`.

## 6. Dependencies
- Re-run idea 09 to confirm its single-mesh result.
- Owner decision before this becomes a binding rule.

Heavy runs stay deferred under the owner's build-only rule: `leave-one-mesh-out-protocol-run` in the backlog holds them.
