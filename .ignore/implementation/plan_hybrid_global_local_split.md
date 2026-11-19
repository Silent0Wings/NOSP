# Implementation Plan: Hybrid global local split (idea 47, owner label x_10)

**Feature Name:** `hybrid-global-local-split`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `hybrid-global-local-split`); mirrored in `.ignore/todo/todo_spatial_splitting.md`
**Playground:** `playground/47_hybrid_global_local_split/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/47_hybrid_global_local_split/`):**
- `scripts/run_flow.py`
- `scripts/train_hybrid.py`
- `cpp/CMakeLists.txt`
- `cpp/src/hgl_label_below_root.cpp`
- `cpp/tests/test_hgl_label_below_root.cpp`
**Outside the idea folder (one block, implementation stage only):** root `CMakeLists.txt`: one guarded `option(...)` plus `add_subdirectory(playground/47_hybrid_global_local_split/cpp)`.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_10):** Use a global axis split at the root only, then 09-style node-wise prediction below. This tests whether global splits fail mainly at depth.

**Problem.** Ideas 01-06 found root planes carry little per-view gain, while idea 09 gained with depth. If the root does not need to vary with the view, it can be fixed and its inference dropped.

### 1.1 Premise check (2026-11-02)
- **"Global" here means one fixed plane for all views**, chosen on training views only. A per-view root would be idea 01, which is reported as a separate arm.
- `nosp_hier_datagen` has no forced-root flag, so labels below a fixed root need a small idea-local tool. It calls the engine and does not edit it.

### 1.2 Non-Goals
- No change to `nosp_hier_datagen` or `nosp_recursive_eval`.
- No oriented roots (`design_intent.md` §1.3).

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 09's recorded full verdict is PASS 3/3, with model / depth-2 heuristic cost 0.9601, 0.9821 and 0.9449 per seed and model / label tree 0.9795, 1.0019 and 0.9640. Its integrity is BROKEN (flow hash), so it does not count until re-run.
- `nosp_headroom_audit` measures best-constant versus per-view root (1.25 % oracle gain on idea 09's dataset).

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```cpp
namespace nosp::spatial::hgl {
struct FixedRoot { std::uint8_t axis; float t; };
// Labels each view's greedy tree below root; root is never re-chosen.
[[nodiscard]] HierDataset LabelBelowRoot(std::span<const Triangle> mesh, FixedRoot root,
                                         std::span<const CameraPose> poses, const HierConfig& cfg);
}
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Choose the root by lowest pooled measured cost among the training views' candidates.
- **Stage 2, Item 2:** Label below that root with the idea-local tool, and train the below-root model.
- **Stage 2, Item 3:** Score H0 (idea 09 recipe), H1 (fixed root + model) and H2 (per-view root label + model, reported) with one tool.

### Stage 3: Verification
- **Stage 3, Item 1:** CTest under label `hgl`: the root is identical on every view, triangles are conserved, and parity with `BruteForceIndex` holds for a sample of rays.
- **Stage 3, Item 2:** pytest: the root is selected from training views only.
- **Stage 3, Item 3:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 4:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 5:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 6:** C++ tools are offline and add nothing to a query or render loop, so `NOSP_EXPECT_NO_ALLOC` does not apply unless a tool's kernel is later used at runtime. Tests register with CTest under the idea's own label, with no warnings under MSVC `/W4`.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every seed: pooled H1 (fixed root + node-wise below) cost / pooled H0 (fully node-wise) cost on the held-out views <= 1.0, and pooled H1 cost / pooled depth-2 heuristic cost < 1.0

- **GateSpec:** every seed, min 3 units, `ratio_vs_node_wise <= 1.0` and `ratio_vs_heuristic < 1.0`, baseline: idea 09's recipe and the longest-axis heuristic.
- **Pre-check (may end the flow with FAIL):** None.
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/47_hybrid_global_local_split/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder and the one root `CMakeLists.txt` block, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/hybrid_global_local_split/`, never under `build/`.

## 6. Dependencies
- Re-run idea 09 to confirm the base.
- One guarded `add_subdirectory` block in root `CMakeLists.txt` (implementation stage only).

Heavy runs stay deferred under the owner's build-only rule: `hybrid-global-local-split-run` in the backlog holds them.

## Re-run 2026-11-07 (passing-ideas review)

Bug 47-1 of `.ignore/review/passing_ideas_2026-11-07.md`: H0 trained 60 epochs, not idea 09's 120. Fixed in commit 65042951 (test `test_h0_trains_with_the_controls_settings`), then re-run in full (`run_all.bat --force`, log `.ignore/review/reruns_2026-11-07/47_hybrid_global_local_split.full.log`). The gate and view counts are unchanged.

| | verdict | H1 / H0 (1337, 7, 42), gate ≤ 1 | H1 / heuristic, gate < 1 |
|---|---|---|---|
| old | PASS 3/3 | 0.99292, 0.99346, 0.99331 | 0.98632, 0.98397, 0.98691 |
| new | PASS 3/3 | 0.99001, 0.99198, 0.98935 | 0.98431, 0.98224, 0.98170 |

The confirmation idea 61 (`playground/61_hybrid_root_confirm/`, 1024 / 256 views) **PASSED 3/3**: H1 / H0 0.98987, 0.99177, 0.99081; H1 / heuristic 0.98103, 0.98193, 0.98197. H1 / SAH is 1.010-1.011 (reported, not gated).

