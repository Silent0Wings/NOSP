# Implementation Plan: Spec Contract Reconciliation (One Authority Per Cross-Module Contract)

**Feature Name:** `spec-contract-reconciliation`
**Plan Status:** 🟡 Planned
**Target Files:**
- `.ignore/architectural_solution.md` (new "§6 Frozen Contracts" section; §3.1/§3.3 pointer lines)
- `include/nosp/Core.hpp` (split-range `constexpr` constants, pose-record endianness note, quaternion convention comment)
- `.agents/AGENTS.md` (namespace list gains `nosp::math`; `tests/` added to Directory Roles)
- `.ignore/todo/todo_camera_rig.md`, `.ignore/todo/todo_spatial_splitting.md` (diverging statements to correct)
- `.ignore/implementation/plan_optimal_slice_evaluator.md`, `.ignore/implementation/plan_pose_serializer.md` (diverging statements to correct)
- `.ignore/nosp_architecture_model_view.md`, `.ignore/Model architecture/model_architecture.md` (diverging spec statements)
**Architectural References:**
- Backlog entry: `spec-contract-reconciliation` in `.ignore/todo/todo.md` (line 109)
- `.ignore/architectural_solution.md` §3.1 (offset sweep `t ∈ [0.1, 0.9]`, cost `w1..w4`), §3.3 (7D pose input)
- `.ignore/design_intent.md` (figure-over-spec precedence — sub-task `design-intent-precedence` already recorded there)
- `.agents/AGENTS.md` — "Namespaces & Modern C++ Idioms" and "Directory Roles & Boundaries"

---

## 1. Problem Statement & Scope

### 1.1 Problem
The same cross-module contract is defined differently in different documents: the camera pose record is a 36-byte packed struct with `viewpointId` in `include/nosp/Core.hpp` while the tracker's pose-serializer description disagrees; the split offset domain is `t ∈ [0.1, 0.9]` in arch §3.1, `[0.0, 1.0]` with `Δt = 0.02` in `plan_optimal_slice_evaluator.md`, a 0.05 step in `todo_spatial_splitting.md`, and a runtime clamp elsewhere; the network input exists as a 7D vector (arch §3.3), an 8D variant, and a Fourier-encoded variant; quaternion handedness, ground-truth cost, ONNX artifact names, and the partitioning target level (triangle splits vs instance culling) also disagree. Whatever implementation lands first silently freezes one variant, and later reconciliation becomes a breaking change.

### 1.2 Scope
- Record exactly one decision per contract in a new "§6 Frozen Contracts" section of `.ignore/architectural_solution.md`.
- Propagate every decision to the diverging documents so each points at §6 instead of restating values.
- Freeze the code-visible contracts (split-range constants, pose static_assert + endianness, quaternion convention) in `include/nosp/Core.hpp`.
- Add `nosp::math` and `tests/` to the sanctioned layout in `.agents/AGENTS.md`.

### 1.3 Non-Goals
- No algorithm or behavior changes — constants mirror today's chosen behavior; no new abstractions beyond `constexpr` values and comments.
- No backlog grading, no checkbox ticking, no plan-link edits beyond this entry's own link.
- No changes to `tools/training/` code; only documentation references there are aligned.

## 2. Architectural Principles & Golden Rules
- **Single source of truth:** §6 of `architectural_solution.md` is the only authority; other documents reference it, never restate it.
- **Decide once, propagate everywhere:** a contract is done only when code, specs, plans, and trackers agree.
- **Recommendations become decisions:** the entry's recommended choices (raw feature set with in-graph Fourier encoding, `Ct·boxTests + Ci·triTests` primary label cost) are adopted unless Stage 1 review contradicts them (scoped assumption).
- **Reference hygiene, English only:** a superseded value may survive only inside an explicit history/rationale note; never cite a non-existent path.

## 3. Already-Implemented / Baseline State
- `design-intent-precedence` sub-task is already `[x]`: `.ignore/design_intent.md` records figure > spec precedence, the panel-② Fibonacci exception, and the XZ horizontal-split rename in `.ignore/nosp_architecture_model_view.md`.
- `include/nosp/Core.hpp` today: axis-only `SpatialSplit`, packed `CameraPoseRecord` with `static_assert(sizeof == 36)`; no endianness note, no split-range constants, no quaternion convention comment.
- `.ignore/architectural_solution.md` has §1–§5 only — no "§6 Frozen Contracts" yet.
- Confirmed divergences: arch §3.1 `t ∈ [0.1, 0.9]` with the `w1..w4`/BalancePen cost; `plan_optimal_slice_evaluator.md` Item 1 uses `t ∈ [0.0, 1.0]`, `Δt = 0.02`; `todo_spatial_splitting.md` speaks of `t_depth ∈ [0.05, 0.95]`; arch §3.3 pins a 7D pose input.
- The artifact-name split is live: the arch doc uses `nosp_model1.onnx` while `.agents/AGENTS.md` uses `nosp_model1_general.onnx` / `nosp_model2_lut.onnx`.

## 4. Staged Implementation Breakdown

### Stage 1: Decision Log (§6 Frozen Contracts)
- **Stage 1, Item 1:** Append "§6 Frozen Contracts" to `.ignore/architectural_solution.md` with one numbered subsection per contract: pose record, split offset range/step/clamp, feature vector, quaternion convention, cost function, partition-target mapping, artifact + tensor names, sanctioned namespace list. Each subsection states THE value, its rationale, and every document that previously disagreed.
- **Stage 1, Item 2 (`pose-record-size`):** Freeze the 36-byte packed `CameraPoseRecord` (`pos[3]`, `rot[4]`, `fov`, `viewpointId`) as authoritative; record explicit little-endian byte order; locate the exact disagreeing wording in `.ignore/todo/todo_camera_rig.md` (its compact `PoseBinaryRecord` description) and in `plan_pose_serializer.md` for Stage 2 correction.
- **Stage 1, Item 3 (`split-offset-range`):** Freeze search range, step, and runtime clamp as three named values (code constants land in Stage 2); state which document's figure is superseded.
- **Stage 1, Item 4 (`feature-vector-contract`, `quaternion-convention`):** Adopt raw features = normalized position + view direction + FOV with Fourier encoding inside the ONNX graph (C++ encoder stays trivial); freeze camera→world rotation with `q_w ≥ 0` canonicalization and the polar axis on Raylib's Y-up convention.
- **Stage 1, Item 5 (`cost-function-contract`, `partition-target-clarification`, `artifact-names`, `namespace-list`):** Freeze `Ct·boxTests + Ci·triTests` as the primary label cost (arch `w1..w4` terms demoted to logged auxiliary metrics); document how `NOSPNeuralIndex` maps a predicted triangle-level split onto instance AABBs; freeze ONNX file and tensor names (`camera_pose`, `axis_logits`, `split_offset`); record the AGENTS.md layout additions.

### Stage 2: Propagate To Code And Documents
- **Stage 2, Item 1:** `include/nosp/Core.hpp` — add the three split-range `constexpr` constants, an endianness + record-version comment beside the `static_assert`, and the frozen quaternion convention doc comment.
- **Stage 2, Item 2:** Correct tracker/plan statements: the pose-record wording in `.ignore/todo/todo_camera_rig.md`, the offset step in `.ignore/todo/todo_spatial_splitting.md`, sweep-range/layout notes in `plan_optimal_slice_evaluator.md` and `plan_pose_serializer.md` (add §6 pointers without rewriting historical checkmarks).
- **Stage 2, Item 3:** Correct spec statements: one-line "frozen in §6" pointers in arch §3.1/§3.3, `.ignore/nosp_architecture_model_view.md`, and `.ignore/Model architecture/model_architecture.md`; unify ONNX artifact names to the AGENTS.md pair everywhere.
- **Stage 2, Item 4:** `.agents/AGENTS.md` — add `nosp::math` (geometry utilities) to the namespace list and `tests/` to the sanctioned Directory Roles.

### Stage 3: Verification
- **Stage 3, Item 1:** Grep sweep for every superseded variant (a 32-byte pose record, `t ∈ [0.1, 0.9]` stated as current, `0.02`/`0.05` stated as THE step, the 8D raw input, `nosp_model1.onnx`, "XY plane" horizontal split) — every surviving hit must sit inside a history/rationale note.
- **Stage 3, Item 2:** `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` both report 0.
- **Stage 3, Item 3:** Full build plus `ctest --output-on-failure` unchanged: Core.hpp edits are comment/constant additions and the 36-byte `static_assert` must still compile.

## 5. Definite Acceptance Criteria
1. `.ignore/architectural_solution.md` contains §6 Frozen Contracts with one recorded decision for every sub-task of the entry (its `Done when`).
2. A grep for each superseded variant finds no hits outside history notes (its `Done when`).
3. `include/nosp/Core.hpp` exposes named split-range constants, an endianness note, and the quaternion convention; `static_assert(sizeof(CameraPoseRecord) == 36)` still passes.
4. `.agents/AGENTS.md` sanctions `nosp::math` and `tests/`.
5. Both integrity scripts report 0 problems; ctest stays green with zero behavior change.
