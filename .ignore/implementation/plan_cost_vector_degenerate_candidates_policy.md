# Implementation Plan: Unified Policy for Non-Finite (Degenerate) Cost Candidates

**Feature Name:** `cost-vector-degenerate-candidates-policy`
**Plan Status:** 🟡 Planned
**Target Files:**
- `tools/training/nosp_train/losses.py` (policy section + notes at the mask/cap sites)
- `src/spatial/OptimalSliceEvaluator.cpp` (labeler sentinel documentation)
- `tools/training/tests/test_losses.py`, `tools/training/tests/test_composite_loss.py` (behavior verification)
- `tests/spatial/test_optimal_slice_evaluator.cpp` (C++ verification for the touched file)
**Architectural References:**
- Backlog entries: `cost-vector-degenerate-candidates-policy` in `.ignore/todo/todo.md` and mirrored in `.ignore/todo/todo_models_ml.md` (Follow-ups 2026-10-06 block)

---

## 1. Problem Statement & Scope

### 1.1 Problem
Every dataset row carries 19 non-finite candidates at the t-grid extremes (k = 0,1,49,50 | 51-54 | 97-101 | 102-104 | 150-152 of 153), emitted by the labeler as an infinity sentinel. Two policies currently coexist with no written rationale: the composite training term MASKES them (zero value, zero gradient — `expected_cost_at_offset` explicitly replaced the older synthetic-penalty policy), while the frozen metrics primitives (`interpolated_offset_cost`, `expected_cost_loss` and their NumPy twins) still cap them at 10x max-finite via `_cap_infinite`. The labeler's ±inf sentinel choice is likewise only implicit in code. A reader cannot tell whether this split is deliberate or drift.

### 1.2 Scope
- Make training and metrics use one documented policy — OR document the split explicitly at both sites.
- Write down the labeler's ±inf sentinel choice and its rationale.
- Record the future-schema consideration: an explicit candidate-validity mask (future work note only).

### 1.3 Non-Goals
- No dataset schema change and no new mask field in the record format — that is the "future schema" note, not this entry.
- No behavior change to the frozen metrics primitives unless Stage 1 deliberately chooses unification; default is documentation of the existing split.
- No training-math redesign, no C++ logic change beyond comments — planning mode.

## 2. Architectural Principles & Golden Rules
- **One policy, explicitly stated:** if two behaviors coexist, both must cite one shared policy section and say why they differ.
- **Frozen primitives stay frozen:** `interpolated_offset_cost` / `expected_cost_loss` semantics are a metrics contract; changing them needs a deliberate, documented decision, not a drive-by edit.
- **Sentinel hygiene:** non-finite sentinels must be `isfinite()`-maskable and never NaN-propagating.
- **Single source of truth:** the policy text lives once in `losses.py`; sites reference it.
- **Reference hygiene:** never cite a path that does not exist — the reference checker counts it as broken.

## 3. Already-Implemented / Baseline State
- `tools/training/nosp_train/losses.py` — two coexisting policies:
  - MASK: `expected_cost_at_offset` (torch) and `expected_cost_at_offset_numpy` exclude non-finite candidates entirely (zero value, zero gradient); their docstrings state this "replaces the older synthetic-penalty policy (cap +inf at 10x max-finite) in this term", and the soft-label side excludes them the same way (softmax(-inf)).
  - CAP: `_cap_infinite` (invalid_multiplier = 10.0) replaces +inf with 10x per-sample max finite cost; used by `expected_cost_loss`, `interpolated_offset_cost` and their `_numpy` twins.
- `src/spatial/OptimalSliceEvaluator.cpp` — the labeler publishes `std::numeric_limits<float>::infinity()` as the sentinel: cost vectors are pre-filled with inf, rejected/degenerate candidates "stay +infinity in the cost vector", with existing comments about not publishing silent sweeps of infinities (view-depth-degenerate-split-guard).
- Tests already pin both behaviors: `tools/training/tests/test_losses.py` (c_best override, cap semantics) and `tools/training/tests/test_composite_loss.py` (masked expected-cost term, `loss_cost` reporting); C++ coverage in `tests/spatial/test_optimal_slice_evaluator.cpp`.
- `masked_smooth_l1`'s non-finite TARGET masking is a separate label-availability concern (depth labels), referenced but distinct from candidate masking.

## 4. Staged Implementation Breakdown

### Stage 1: Decide & Write the Policy
- **Stage 1, Item 1:** Decide explicitly between (a) unifying on mask everywhere — which changes metrics semantics, degenerate candidates become excluded instead of penalized — or (b) keeping and documenting the split: MASK for training gradients (a degenerate candidate is "not scored"), CAP for frozen evaluation metrics (scored but penalized 10x so values stay finite and rank degenerate choices below any valid one). Scoped assumption: (b) is the default recommendation because the metrics primitives are frozen per the entry's note; switch to (a) only if the metric tests and downstream reports prove semantics-compatible.
- **Stage 1, Item 2:** Write the single "Non-finite candidate policy" section into the `tools/training/nosp_train/losses.py` module docstring: which functions mask, which cap, why, and the 19-of-153 grid positions carried by every row.
- **Stage 1, Item 3:** Record the decision plus the rejected alternative in the plan's Execution Status when run, so the choice is auditable.

### Stage 2: Apply at Both Sites
- **Stage 2, Item 1:** Add pointer notes at the cap sites (`_cap_infinite`, `expected_cost_loss`/`_numpy`, `interpolated_offset_cost`/`_numpy` docstrings) and at `expected_cost_at_offset` referencing the module policy section — every mask/cap site links back to it.
- **Stage 2, Item 2:** Document the labeler's sentinel in `src/spatial/OptimalSliceEvaluator.cpp` at the rejection/refill sites: rejected and degenerate candidates remain `+infinity` in the cost vector by contract, chosen over NaN because `isfinite()` masking is exact, sorting stays defined, and no NaN propagation enters the schema.
- **Stage 2, Item 3:** Add the future-schema note to the policy section: an explicit candidate-validity mask (one bit per k) would remove sentinel ambiguity in a future dataset schema — noted, not implemented (Non-Goal).

### Stage 3: Verification
- **Stage 3, Item 1:** `python -m pytest tools/training/tests/test_losses.py tools/training/tests/test_composite_loss.py` — unchanged expectations pass (documentation-only), or, if Stage 1 chose unification, the affected expectations are updated deliberately and justified.
- **Stage 3, Item 2:** Rebuild and run the spatial test for the touched C++ file: `tests/spatial/test_optimal_slice_evaluator.cpp` green under `ctest` (comment-only change; no logic diff).
- **Stage 3, Item 3:** Grep `losses.py` and `OptimalSliceEvaluator.cpp` for policy references — every cap/mask/sentinel site cites the policy, and no third policy (another multiplier, another sentinel) exists in either file.

## 5. Definite Acceptance Criteria
1. `tools/training/nosp_train/losses.py` contains exactly one documented "Non-finite candidate policy", and every mask/cap site references it (`Done when`, clause 1 — either one policy or the split documented at both sites).
2. The labeler's ±inf sentinel choice is written down in `src/spatial/OptimalSliceEvaluator.cpp` with its rationale (`Done when`, clause 2).
3. The candidate-validity-mask idea is recorded as a future-schema consideration with no schema change made (`Done when`, parenthetical clause).
4. Behavior is unchanged unless unification was chosen: pytest green on both loss test files, and `tests/spatial/test_optimal_slice_evaluator.cpp` passes after rebuild.
5. No files outside the Target Files list are modified; no dataset format or C++ logic changes.
