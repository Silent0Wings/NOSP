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


---

## 7. Validity review (2026-10-10): the MASK policy is a loss-function defect, not a documentation gap

**Measured (read-only script over `nosp_schema.load_nosp_dataset`, both canonical bunny datasets):** the non-finite pattern is identical on every view (it is a property of the mesh's centroid distribution and the 5 % guard, not of the camera): X `k ∈ {0,1,2,45..50}`, Y `k ∈ {0,44..50}`, Z `k ∈ {0..11,48..50}`, 32 cells per view, 9/8/15 per axis (matches `headroom_audit_bunny_multidist.md` 17.65 % / 15.69 % / 29.41 %). The backlog's "19 at the grid extremes" describes the retired synthetic file. On the bunny, Z has `t ∈ [0.00, 0.22]` degenerate and Y has `t ∈ [0.88, 1.00]` degenerate, i.e. **inside the offset head's band (0.1, 0.9)** (`model1_architecture.py:26`, scaled sigmoid). 100 % of views have a fully masked span reachable by the head.

**Why that breaks the training objective.** `expected_cost_at_offset` (`losses.py:437-531`) sets `per_axis = 0` for a fully masked span and renormalizes onto the one finite neighbour for a half-masked span. Then `E[C] = Σ_a p(a)·per_axis(a)` is **minimized** by putting axis mass on Z with `t_hat ∈ (0.1, 0.22)`: cost 0, below any valid candidate and below `C_best`, so `E[C]/C_best = 0 < 1`, contradicting the docstring's "≥ 1 when `c_best` is the record's own optimum". The analogy with `masked_smooth_l1` is wrong: masking an unavailable *target* removes supervision; masking an unavailable *action* makes it free. Both Model 1 configs (`model1_generalizer.yaml`, `model1_cost_aware.yaml`) train with `loss.kind = expected_cost`, where the axis head gets NO other gradient (`model1.py:461-467`), so the only axis signal is this term. `tests/test_composite_loss.py:272-332` pins the defective behaviour ("a fully masked span is worth exactly 0").

**Decision change.** Stage 1, Item 1's scoped default (b) "keep the split, document it" is withdrawn for the training term. The composite term must make degenerate candidates **unattainable**, by one of:
- (M1) **renormalize over finite candidates**: `E[C] = Σ_a w_a·c_a / Σ_a w_a` with `w_a = p(a)·m_a`, where `m_a` = 1 when the span at `t_hat` has a finite cost on axis `a`, else 0; a row with every axis masked contributes 0 and is counted. Mass on a degenerate axis is redistributed, never rewarded; the oracle bound `E[C]/C_best ≥ 1` holds again.
- (M2) **cap** (the frozen metrics policy, `_cap_infinite`, 10× max finite): degenerate choices are penalized; the gradient at the band boundary pushes `t_hat` away from the degenerate band.
Scoped recommendation: (M1) for the normalized deployment objective (keeps `E[C]/C_best ∈ [1, ∞)` with no synthetic penalty magnitude), (M2) unchanged for the frozen metrics. Record both in the policy section; the metrics/training split then has a *reason* (unattainable vs penalized) instead of drift.

**Added sub-items**
- Stage 1, Item 4: reproduce the table above with a committed script (`tools/training/cost_vector_degeneracy_report.py --dataset`), including the per-axis `t` ranges that are degenerate and whether they intersect the head's band; evidence file `.ignore/benchmark_results/cost_vector_degeneracy_bunny.md`.
- Stage 1, Item 5: on a bound Model 1 run (re-export predictions from the `m2_bunny_multidist` run dirs; only reports were kept), measure the share of predictions with `axis = Z ∧ t < 0.22` or `axis = Y ∧ t > 0.88` per split and seed, versus the label share (Z = 1 row on bunny_5000, 542 rows on multidist). A share above the label share is the signature of the exploit.
- Stage 2, Item 4: implement (M1) in `expected_cost_at_offset` and its NumPy twin behind one documented rule; `composite_model1_loss` unchanged (it only calls the term).
- Stage 3, Item 4: replace the pinning test's "worth exactly 0" assertions with: (i) a row whose only finite candidates cost 100 and whose masked axis gets all mass → `E[C] = 100` (not 0) under (M1); (ii) `E[C]/C_best ≥ 1 − 1e-6` for random `(p, t_hat)` on the real cost vectors of 64 bunny records; (iii) the gradient into `p` can never lower the loss by moving mass onto a degenerate axis; (iv) bit-identity with the old term on rows with no non-finite candidate.
- Stage 3, Item 5: re-run `model1_generalizer.py --seeds 1337,2024,7` on `bunny_dataset_5000.nospds` with the fixed term and record axis accuracy / MAE / `E[C]/C_best` beside the 2026-10-09 numbers (0.81 ± 0.016); a change in either direction is a result, not a target.

**Acceptance criteria amended:** criterion 4 becomes "behaviour is changed deliberately for the training term under (M1), with the tests above green and the metrics primitives unchanged"; new criterion 6: `E[C]/C_best ≥ 1` holds on every record of both canonical datasets for any `(p, t_hat)`.
