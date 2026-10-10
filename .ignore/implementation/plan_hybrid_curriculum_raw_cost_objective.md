# Implementation Plan: Stage-2 Cost Objective Scale for the Hybrid Curriculum

**Feature Name:** `hybrid-curriculum-raw-cost-objective`
**Plan Status:** 🟡 Planned
**Target Files:**
- `tools/training/nosp_train/loss.py` (stage-2 configuration + documented decision)
- `tools/training/nosp_train/losses.py` (shared helper contract notes only — math stays single-sourced)
- `tools/training/train_model1.py` (training loop reports the normalized cost metric)
- `tools/training/tests/test_model1_trainer.py`, `tools/training/tests/test_composite_loss.py` (metric assertions)
**Architectural References:**
- Backlog entries: `hybrid-curriculum-raw-cost-objective` in `.ignore/todo/todo.md` and mirrored in `.ignore/todo/todo_models_ml.md` (Follow-ups 2026-10-06 block)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`HybridMultiTaskLoss` stage 2 minimizes the RAW unnormalized expectation E[C] (~31k magnitude). Observed validation loss scales exactly with the cost weight alpha (10344 / 20679 / 31016 at alpha = 1/3, 2/3, 1), so loss values are unreadable across the curriculum, and at full cost weight the offset head trades bestT fidelity for cost (MAE rises to ~0.32). The choice of scale was never made deliberately — it is pre-existing semantics that only became visible after the NaN poisoning was fixed — while the shared `expected_cost_at_offset` helper already supports both raw and C_best-normalized configurations (`model1.compute_loss` uses the normalized one).

### 1.2 Scope
- Decide the stage-2 objective scale deliberately (raw vs C_best-normalized vs batch-mean-normalized) and document the decision.
- Report a normalized cost metric beside the raw loss so training health is readable at alpha > 0.
- Keep the shared loss math in `nosp_train/losses.py` single-sourced: only configuration and reporting change.

### 1.3 Non-Goals
- No change to `model1.compute_loss`'s normalized deployment objective or to the ONNX contract.
- No new loss terms, no curriculum-schedule redesign beyond the alpha weighting needed by the chosen scale.
- No C++ changes — planning mode.

## 2. Architectural Principles & Golden Rules
- **One math, many configurations:** shared terms live once in `losses.py`; `loss.py` is a curriculum adapter that owns only weights and reporting.
- **Deliberate over default:** the scale choice must be recorded with the evidence (alpha sweep numbers, MAE tradeoff), not implied by code.
- **Readable metrics:** a training-health metric must be scale-stable across alpha so runs are comparable.
- **No deployment drift:** the normalized deployment objective (`model1.compute_loss`) stays byte-identical in behavior.
- **Reference hygiene:** never cite a path that does not exist — the reference checker counts it as broken.

## 3. Already-Implemented / Baseline State
- `tools/training/nosp_train/loss.py`: `HybridMultiTaskLoss.get_alpha` linear schedule; `compute_cost_aware_loss` and `forward` call `expected_cost_at_offset(..., c_best=None)` (RAW E[C]); the returned metrics dict exposes only the raw `loss_cost` alongside `loss_ce`, `loss_smooth_l1`, `loss_depth`, `loss_mode`, `alpha`.
- `tools/training/nosp_train/losses.py`: `expected_cost_at_offset` (line 426) documents `c_best=None` = raw expectation vs `c_best` = E[C]/C_best; non-finite candidates are masked (zero value/gradient).
- `tools/training/nosp_train/model1.py`: `compute_loss` passes `c_best=batch["best_cost"]` and split metrics already report `expected_cost_ratio` (E[C]/C_best); `val_expected_cost_ratio` is an experiment monitor in `nosp_train/experiment.py`.
- Callers of `HybridMultiTaskLoss`: `tools/training/train_model1.py` `train()` — which currently DISCARDS the metrics dict (`loss, _ = criterion(...)`) — and `tools/training/nosp_train/ablations.py`.
- Tests that pin current behavior: `tools/training/tests/test_model1_trainer.py` (`test_hybrid_loss_cost_aware` asserts `metrics["loss_cost"] > 0.0`), `tools/training/tests/test_composite_loss.py` (curriculum blending + finite-loss checks).

## 4. Staged Implementation Breakdown

### Stage 1: Measure & Decide
- **Stage 1, Item 1:** Reproduce the alpha sweep that produced the recorded val losses (10344 / 20679 / 31016 at alpha = 1/3, 2/3, 1) plus the offset-head MAE at full cost weight (~0.32) against the current dataset; store the numbers as the decision baseline in the plan's Execution Status when run.
- **Stage 1, Item 2:** Choose the stage-2 scale deliberately from: (a) keep raw E[C] with alpha weighting, (b) C_best-normalized E[C]/C_best via the helper's existing `c_best` argument, (c) per-batch mean-cost-normalized raw E[C]. Decision criteria: val loss readable across alpha, offset-head MAE not silently sacrificed, no change to `model1.compute_loss`.
- **Stage 1, Item 3:** Document the chosen scale and rationale in the `HybridMultiTaskLoss` class docstring (and the module header of `nosp_train/loss.py`) — the "chosen deliberately and documented" half of `Done when`.

### Stage 2: Implement the Chosen Configuration & Normalized Reporting
- **Stage 2, Item 1:** Apply the choice only in `nosp_train/loss.py` (`compute_cost_aware_loss` and the `forward` call's `c_best=` / weights); `losses.py` keeps the math untouched — if wording about the `c_best` contract needs clarification, that is a docstring edit only.
- **Stage 2, Item 2:** Add a normalized cost metric (e.g. `loss_cost_norm`, mean E[C]/C_best for the batch) to the `HybridMultiTaskLoss` metrics dict, emitted whenever `cost_active`.
- **Stage 2, Item 3:** Surface both metrics at the training loop: update `train()` in `tools/training/train_model1.py` to consume the metrics dict (it is dropped today) and print raw + normalized cost beside the epoch/validation line; verify `nosp_train/ablations.py` records them in its per-run records.

### Stage 3: Verification
- **Stage 3, Item 1:** Extend `tools/training/tests/test_model1_trainer.py` and `tools/training/tests/test_composite_loss.py`: metrics contain `loss_cost` and `loss_cost_norm`, both finite at alpha > 0, and for a controlled batch `loss_cost_norm ≈ loss_cost / mean(c_best)`.
- **Stage 3, Item 2:** Run `python -m pytest tools/training/tests` — the full suite (15 files) green; `test_composite_loss.py`'s curriculum and parity assertions untouched by the configuration change.
- **Stage 3, Item 3:** Run one alpha > 0 training epoch and capture the printed report showing the normalized metric beside the raw loss as the `Done when` evidence.

## 5. Definite Acceptance Criteria
1. The stage-2 objective scale is chosen deliberately and documented in `tools/training/nosp_train/loss.py` with the reproduced alpha-sweep evidence (`Done when`, clause 1).
2. Every run with alpha > 0 reports a normalized cost metric beside the raw loss in the training output (`Done when`, clause 2).
3. `model1.compute_loss`'s normalized deployment objective is behaviorally unchanged — `test_composite_loss.py` parity tests pass without edited expectations.
4. Raw + normalized cost metrics are both finite for all alpha values on a real-cost batch; `loss_cost_norm` is scale-stable (varies by <10% between alpha = 1/3 and alpha = 1 checkpoints of equal quality).
5. `python -m pytest tools/training/tests` exits 0; no files outside the Target Files list are modified.


---

## 6. Validity review (2026-10-10)

1. **The raw scale does not only make the loss unreadable; it switches the supervised terms off.** The curriculum is `L = (1−α)(CE + λ·SmoothL1) + α·E[C]` with raw `E[C] ≈ 3·10⁴`. At `α = 1/3` the cost term is `10⁴` against supervised terms of order 1, so the gradient is ≥ 99.99 % cost from the first cost-aware epoch; the "smooth blend" is nominal. Any decision other than a normalized scale (option (b), `c_best = batch["best_cost"]`, as `model1.compute_loss` already does) keeps that defect. Recommendation: choose (b); the alpha sweep values 10344 / 20679 / 31016 are exactly `α·31k` and already show it.
2. **Interaction with `cost-vector-degenerate-candidates-policy` §7.** `expected_cost_at_offset` scores a fully masked span as 0, and on the bunny the Z axis is degenerate for `t < 0.22` inside the head's band. With raw E[C] at full weight the cheapest move for the optimizer is axis mass on Z at a low `t_hat`, a plausible cause of the recorded offset MAE rising to ~0.32 at `α = 1`. Stage 1, Item 1 must therefore also record, from the same sweep, the share of predictions landing in the degenerate bands (Z ∧ t < 0.22, Y ∧ t > 0.88); and Stage 2 must land **after** the (M1) renormalization of that plan, otherwise `loss_cost_norm` can read below 1 and look better than the oracle.
3. **Normalized metric sanity gate (new Stage 3, Item 4):** on every real batch, `loss_cost_norm ≥ 1 − 1e-6` (the oracle bound), and `loss_cost_norm` of the oracle labels `(bestAxis, bestT)` fed as predictions equals 1.0 exactly. Add both as assertions in `test_composite_loss.py`.
4. **Data source:** every number in this plan's evidence must come from a canonical bunny dataset (`bunny_dataset_5000.nospds` or `bunny_dataset_multidist.nospds`); `train_model1.py --synthetic` is a smoke mode and may not produce the alpha-sweep evidence.
