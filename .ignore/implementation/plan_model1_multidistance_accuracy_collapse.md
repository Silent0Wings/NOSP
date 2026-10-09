# Implementation Plan: Diagnose & Fix Model 1's Axis-Accuracy Collapse Under Multi-Distance Sampling

**Feature Name:** `model1-multidistance-accuracy-collapse`
**Plan Status:** 🟡 Planned (opened 2026-10-09; nothing in this plan has been executed yet)
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry A5
**Depends on:** `m2-rerun-on-bunny` (done — this plan exists because of its FAIL result), `multi-distance-orbit-sampling` (done — provides `bunny_dataset_multidist.nospds`)
**Target Files:**
- `tools/training/dataset_preprocessor.py` (normalization, input encoding, baselines)
- `tools/training/nosp_train/model1_architecture.py` (`PoseFourierEncoder`, input dim)
- `tools/training/nosp_train/model1.py`, `nosp_train/losses.py` (auxiliary loss term)
- `tools/training/configs/model1_generalizer.yaml`, `model1_cost_aware.yaml`
- `.ignore/benchmark_results/m2_gate_bunny_summary.md` (superseding update once re-measured)

---

## 1. Problem Statement

`m2-rerun-on-bunny` (2026-10-09) measured Model 1 at **0/6 passing runs** on
the multi-distance bunny dataset (6 shells, 0.4×–8× auto-fit radius): axis
accuracy 0.35–0.69 (gate > 0.90; ~0.95 historically on single-distance data),
mean η strongly negative on both splits. `nosp_headroom_audit` independently
confirms the labels ARE learnable (1.25 % headroom). This plan is the
follow-up work `m2_gate_bunny_summary.md` and `goal_execution_tracker.md`
flagged as open: find out why the model can't capture headroom that
demonstrably exists, and fix it.

### 1.1 Candidate causes (external second-opinion review of the M2 report, 2026-10-09; **no code was read for this ranking — treat as hypotheses to test, not conclusions**, per the user's standing "test, never assume" preference)

Ranked by the reviewer's own estimate of likelihood, highest first:

1. **Weak/non-smooth loss gradient.** `expected_cost` through a 153-point grid
   interpolation may give the offset head almost no useful signal; the axis
   softmax only gets gradient indirectly through expected cost. A model that
   collapses to a pose-independent average choice would look exactly like
   "worse than a fixed split." Axis accuracy 0.35–0.69 is also not far above
   the 0.33 chance rate for 3 classes — consistent with a largely-untrained
   axis head.
2. **No supervised anchor.** Both configs train `expected_cost` only, with no
   auxiliary `CE(axis, bestAxis)` or regression on `bestT`. The historical
   ~0.95 accuracy may have depended on a direct label target this run lacks.
3. **Pose encoding conflates direction and distance.** The best split depends
   on view direction relative to geometry; distance mostly changes magnitude.
   Raw `p_hat` mixes both in the same 3 numbers. Candidate fix: feed
   `dir = p/‖p‖`, `log(‖p‖/r_scene)`, and orientation as separate features.
4. **Global normalization squashes the inner shells** (this session's own
   hypothesis, in `m2_gate_bunny_summary.md` and
   `m2_model1_architecture_training_inference.md` §1). Ranked 4th by the
   external review, not 1st: with Fourier bands up to `2^5·π`, the inner
   shell's small `p_hat` sits in the lowest frequencies (near-constant),
   while the outer shell's angular variation is only resolved at high
   frequency — a specific mechanism for why this would hurt, beyond "the
   numbers are small." Fixed by the same re-encoding as item 3.
5. **Quaternion encoding is discontinuous and not rotation-equivariant.**
   Canonicalizing to `qw >= 0` creates a hard flip at `qw = 0`; sin/cos on
   raw quaternion components has no clear geometric meaning. Candidate fix:
   6D rotation representation, or forward/up vectors directly.
6. **Fourier features may be over-applied.** Up to `2^5` frequency bands on
   6,000 samples risks overfitting / noisy interpolation; early stopping at
   23–154 epochs (well under the 100–200 budget) is consistent with this.
   Candidate: 3–4 bands, applied only to direction.
7. **Evaluation-side mismatches** (secondary, not root causes):
   - `cap_holdout` is an extrapolation test; judge primarily on `interleaved`.
   - The `0.1 + 0.8·σ(·)` offset range may exclude true `bestT` values near
     the band extremes.
   - `val_expected_cost_ratio` (the cost_aware config's monitor) may be noisy
     at batch size 64.
8. **Not the cause:** parameter capacity. ~45k parameters for 6,000 samples is
   not a capacity bottleneck.

## 2. Golden Rules

1. **Isolate before combining.** Test each hypothesis as close to alone as
   possible; do not change encoding, loss, AND architecture in the same run
   and then try to attribute the result.
2. **Cheapest, most diagnostic experiment first** (`single-shell overfit
   sanity check`, stage 1 below) — it separates "the loss/features are
   broken in general" from "this is specifically a multi-distance problem,"
   which every other hypothesis's priority depends on.
3. **Every claim is measured**, on the same dataset
   (`bunny_dataset_multidist.nospds`) and the same 3 seeds (1337, 2024, 7)
   used in the FAIL result, so a fix's effect size is comparable to the
   baseline it is fixing.
4. **No fabricated improvement.** If a stage does not move axis accuracy
   measurably, record that as a negative result (same standard as
   `m2-rerun-on-bunny`'s own FAIL) and move to the next hypothesis — do not
   retune hyperparameters on the same change until it looks good.

## 3. Baseline State (verified 2026-10-09)

- `bunny_dataset_multidist.nospds`: 6,000 records, 6 shells × 1,000 views,
  LEARNABLE per `nosp_headroom_audit --group-by-radius` (1.25 % headroom).
- 6/6 training runs (3 seeds × {interleaved, cap_holdout}) FAIL: axis acc
  0.35–0.69, mean η strongly negative, worse than best-constant-cell on
  every run. Full numbers: `m2_gate_bunny_summary.md`.
- Architecture/training/inference as actually run: fully documented in
  `m2_model1_architecture_training_inference.md` (input encoding, Fourier
  lift, ResMLP trunk, loss, optimizer, both inference paths).

## 4. Implementation Stages (ordered by diagnostic value, per §1.1 "what to try, in order")

1. **Single-shell overfit sanity check.** Train on just one camera-distance
   shell (~1,000 poses) with the exact current loss/features/architecture. If
   it cannot reach ~0.95 axis accuracy (the historical single-radius number),
   the loss or feature pipeline is broken independent of multi-distance
   sampling — fix that FIRST, before touching anything distance-specific.
2. **Add a supervised anchor.** `CE(axis, bestAxis) + lambda * soft-label KL`
   alongside (not instead of) `expected_cost`; compare against the
   `expected_cost`-only baseline on the same seeds.
3. **Re-encode the input.** Replace raw `p_hat` with
   `[dir(3) = p/‖p‖, log(‖p‖/r_scene)(1)]` plus an orientation representation
   (6D rotation or forward/up vectors instead of the raw quaternion) — this
   single change addresses hypotheses 3, 4, and 5 together, since they share
   one root fix.
4. **Fit normalization stats on the train split only** (removes train/test
   leakage in `compute_norm_stats`; expected to be a minor effect, done for
   correctness regardless).
5. **Add baselines to the gate table:** a pose-independent constant predictor
   and a nearest-neighbour-in-direction-space (kNN) predictor. kNN in
   particular answers "is the label learnable from pose alone" independent
   of this specific architecture.
6. **Reduce Fourier bands** (try 3–4, applied only to the direction features
   from stage 3) if overfitting is still visible after stages 1-3.
7. **Re-run the full `m2-rerun-on-bunny` 3-seed × 2-split measurement** with
   whichever combination of the above actually moved axis accuracy, and
   write a new dated section in `m2_gate_bunny_summary.md` (old section left
   untouched, per that plan's own convention).

## 5. Heightened Test Protocol

| HTP | Test | Exact assertion |
|---|---|---|
| U | `single_shell_overfit_reaches_historical_accuracy` | training on 1 shell (~1,000 poses), 3 seeds: mean axis accuracy >= 0.90 (if not, stage 1 is itself the finding — stop and fix the loss/feature pipeline before any other stage) |
| G | `auxiliary_loss_improves_over_expected_cost_only` | same seeds, same dataset: mean axis accuracy with CE+KL anchor > mean axis accuracy with `expected_cost` alone, by more than 1 std |
| G | `direction_log_distance_encoding_improves_accuracy` | same seeds: re-encoded input's mean axis accuracy > raw-`p_hat` baseline by more than 1 std |
| U | `train_only_norm_stats_no_leakage` | `compute_norm_stats` fit on train indices only; val/test features computed from those stats, not their own |
| I | `knn_baseline_in_direction_space` | for k in {1,3,5,10}: kNN-predicted axis accuracy on the test split, reported alongside the model (not a pass/fail gate — a learnability upper bound reference) |
| E | new dated section in `m2_gate_bunny_summary.md` | exact commands, before/after accuracy table, same format as the 2026-10-09 section |

## 6. Risks & Mitigations

- **Stage 1 could itself take real compute/wall-clock time to get right** —
  it is the cheapest diagnostic in this list regardless, so it stays first.
- **Changing the input encoding (stage 3) changes `PoseFourierEncoder`'s
  `in_dim`** — any exported ONNX graph or runtime encoder parity work (M3,
  carried forward from `multi-distance-orbit-sampling`) must be redone against
  whichever encoding wins here, not assumed compatible.
- **Do not conflate this plan's fix with `m2-rerun-on-bunny`'s own done
  status** — that plan is closed with an honest FAIL; this plan's job is the
  follow-up, not a retroactive edit of that result.

## 7. Done When

- Stage 1's sanity check has a recorded answer (pass or fail) before any
  other stage's result is interpreted.
- At least one stage measurably improves axis accuracy on the multi-distance
  dataset, with the same 3-seed discipline as the original FAIL measurement.
- The full `m2-rerun-on-bunny` 3-seed × 2-split M2 gate is re-run with the
  winning change(s) and its result (pass or fail) is recorded honestly in a
  new dated section of `m2_gate_bunny_summary.md`.
