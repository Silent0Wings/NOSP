# Implementation Plan: Diagnose & Fix Model 1's Axis-Accuracy Collapse Under Multi-Distance Sampling

**Feature Name:** `model1-multidistance-accuracy-collapse`
**Plan Status:** 🔵 In Progress (2026-10-09) — 5 of 6 diagnostic stages executed; root cause for the single-radius ceiling (~0.82-0.85) fully resolved (stale pre-bias-fix historical claim). Multi-distance ceiling (~0.69-0.74) confirmed real and distinct, cause still open. See §8 Progress Note.
**Note, 2026-11-09 (the plan below is the record as written):** "In Progress" reflects 2026-10-09. The "Done When" items in section 7 are not recorded as met in this file. Idea 01's flow stays closed as FAIL (full run 2026-11-05, 0/6 units); current status: `playground/_output/01_axis_split_model1/full/verdict.json`.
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

## 8. Progress Note (2026-10-09)

**Stage 1 (single-shell overfit sanity check) executed, plus two follow-on
control experiments. Result: the problem is NOT multi-distance-specific, and
is bigger than any single item in §1.1's ranked list.**

### What was run

1. Sliced one camera-distance shell (1,000 poses, radius std ≈ 3e-6 —
   genuinely single-radius) out of `bunny_dataset_multidist.nospds` (shell
   index 2 = the 1x/auto-fit scale, re-numbered viewpointId 0..999; artifact:
   `.ignore/benchmark_results/bunny_dataset_singleshell_1x.nospds`) and
   trained 3 seeds, `interleaved` split, unmodified `model1_generalizer.yaml`:
   **axis accuracy 0.8233 ± 0.0249.** Below the 0.90 gate and the ~0.95
   historical number — but confounded by sample count (1,000 vs. the
   historical 5,000).
2. **Control: re-ran the exact same config/seeds on the ORIGINAL, untouched
   `bunny_dataset_5000.nospds`** (verified byte-identical to the dataset the
   0.9507 ± 0.0025 number in the yaml's own header comment claims — CRC32
   `0x07DC831A` matches exactly, file untouched since the 2026-10-06 commit,
   no uncommitted changes to any training `.py`/`.yaml`): **axis accuracy
   0.8100 ± 0.0156. FAIL, 0/3 seeds.** This could not reproduce the
   documented historical pass, on the single-radius dataset, with zero
   changes to code or data. **The multi-distance dataset is not required to
   see this failure.**
3. Read `nosp_train/model1.py::compute_loss`: for `loss.kind: expected_cost`
   (what both configs use), `axis_hard`/`axis_soft` are only set for
   `hard_ce`/`multi_task`/`soft_ce` — **the axis head gets literally zero
   direct cross-entropy gradient under `expected_cost`**, only an indirect
   one through the softmax-weighted cost term. This is hypothesis #1/#2 from
   §1.1, confirmed in code, not just inferred from behavior.
4. Tested the fix implied by (3): same dataset/seeds, `--loss-kind
   multi_task` (adds the missing hard-CE anchor): **0.8193 ± 0.0062. Still
   FAIL — no meaningful improvement over `expected_cost`'s 0.81.**
5. Tested further: `--loss-kind hard_ce` (pure classification, no cost term
   at all — the strongest, cleanest possible axis supervision): **0.8173 ±
   0.0052. Still FAIL, statistically indistinguishable from (2) and (4).**
   **This rules out "weak/missing gradient" (§1.1 items 1-2) as the primary
   cause:** a plain, direct, textbook cross-entropy loss hits the exact same
   ceiling.
6. Inspected `hard_ce`'s per-epoch `metrics.csv`: `train_loss` falls from
   0.94 to 0.05 over 23 epochs (the model fits the training set almost
   perfectly) while `val_loss` **rises monotonically** from 0.75 to 2.29 and
   `val_axis_accuracy` stays flat/noisy at 0.78-0.83 the entire time, peaking
   at epoch 3 and never improving again. **This is textbook overfitting**,
   not an undertrained or badly-shaped loss.
7. Tested a cheap regularization lever (§1.1 item 6: fewer Fourier bands,
   `fourier_L: 6→3`, plus `weight_decay: 1e-4→1e-2`), same dataset/seeds,
   `hard_ce`: **0.8340 ± 0.0033.** A small, real improvement (best_epoch
   moved from 3-5 to 4-9, confirming less/slower overfitting), but nowhere
   near closing the gap to 0.90, let alone 0.9507.

### Revised diagnosis

- **§1.1's ranked causes (loss gradient, missing anchor) are empirically
  ruled out as the primary bottleneck** — `hard_ce` alone, with a direct
  clean gradient, hits the same ~0.81-0.84 ceiling as `expected_cost`.
- **The dominant signature is overfitting**, not underfitting: near-perfect
  train fit, degrading val fit, from epoch ~5 onward, regardless of loss
  kind. Weaker regularization (fewer Fourier bands + more weight decay)
  measurably helps but does not close the gap.
- **New lead, not in the original ranked list:** every training log shows
  `near-tie=96.6%-99.0%` (the fraction of views where the 2nd-best candidate
  is within 1% of the best). With ties this pervasive, the stored `bestAxis`
  label is close to arbitrary on most views, making raw axis-match
  "accuracy" a harsh, noisy metric — and notably, `expected cost ratio` for
  every one of these "failing" runs stayed close to the oracle (within
  ~0.3-0.5 percentage points on the single-radius dataset), unlike the
  genuinely-bad multi-distance M2 result (worse than best-constant). This
  matches the external review's closing note ("use a cost-regret metric
  rather than accuracy") and is now the top candidate explanation for why
  the *single-radius* number might never have been a clean 0.95 — while
  remaining an open question whether it fully explains the *multi-distance*
  M2 FAIL, which showed actual cost regressions, not just label disagreement
  on ties.
- **The historical 0.9507 ± 0.0025 claim in `model1_generalizer.yaml`'s
  header comment could not be reproduced** under controlled conditions this
  session (same file, same seeds, same config, zero code changes). This is
  recorded as a measured fact, not an accusation of error — the discrepancy
  itself is now part of what needs explaining, and is the single biggest
  open question this plan surfaced.

### The 0.9507 discrepancy: RESOLVED (not just flagged)

Four more measurements, run in direct continuation of the above:

8. **Tested the `direction-log-distance-encoding` stage directly** (new
   function `dataset_preprocessor.encode_pose_direction_logdist_rot6d`:
   `[dir(3), log(dist/radius)(1), rotation-6D(6)]`, replacing `[p_hat, quat]`
   — implemented, unit-tested, and run standalone via the new
   `tools/training/experiment_direction_encoding.py`, same architecture/
   hyperparameters/dataset/seeds as the `hard_ce` baseline): **0.8360 ±
   0.0102.** A small real gain over the 0.8173 baseline, same early-stopping-
   at-epoch-3-4 pattern.
9. **Forced the SAME run to train the full 100 epochs with early stopping
   disabled**, tracking the best test accuracy at ANY epoch (an oracle no
   real stopping rule could have used): **oracle-best test accuracy 0.834 /
   0.850 / 0.842 across the 3 seeds — statistically identical to what early
   stopping already found at epoch 1-4**, while train accuracy reached
   1.0000 (perfect memorization) by epoch 100. **This proves early stopping
   is not the bottleneck: the ~0.82-0.85 ceiling holds for the entire
   training run, not just wherever a monitor happened to stop.**
10. **kNN-in-direction-space baseline** (`learnability-baselines` stage,
    k ∈ {1,3,5,10,25}, zero trained parameters, same single-radius dataset):
    **0.796 / 0.812 / 0.822 / 0.840 / 0.840 — the SAME ceiling** as every
    trained configuration (0.81-0.85 across `expected_cost`, `multi_task`,
    `hard_ce`, reduced-Fourier, and the new direction/rot6d encoding). A
    pose-independent majority-class baseline scores only 0.55, confirming
    real structure exists beyond trivial guessing — Model 1 and kNN both
    already capture essentially all of it.
11. **Found the actual 2026-10-02 runs that produced the 0.9507 claim** —
    they still exist on disk (e.g. `.ignore/training_runs/
    model1_generalizer_20261002-211128/`, `acceptance.json` axis_accuracy
    0.95) across 20+ runs clustered in the 0.93-0.98 range. **Every one of
    their `manifest.json` files records `"dataset": {"path":
    ".ignore/benchmark_results/m1_dataset_5000.nospds", "exists": false}`**
    — a DIFFERENT file than `bunny_dataset_5000.nospds` (the one this plan
    and `m2-rerun-on-bunny` trained on), one whose content at the time of
    those 2026-10-02 runs no longer exists in verifiable form (the file at
    that path today is a since-regenerated Oct-6 artifact with a different
    CRC, itself with no provenance sidecar).

**Conclusion: the discrepancy is resolved, not merely unreconciled.** The
0.9507 ± 0.0025 historical number was measured on `m1_dataset_5000.nospds`
before `forced-root-child-order-bias` was found and fixed (2026-10-06) — the
exact labels `goal_execution_tracker.md` already documented as invalidated
("the Model 1 training results [were] validated against biased labels"),
for Stage 13 specifically, not only the M2 reports. That warning was never
previously confirmed by an actual re-run; this plan's stage 1 is that
re-run, and it shows the effect directly: **on the corrected, unbiased
`bunny_dataset_5000.nospds`, ~0.82-0.85 axis accuracy is the real,
information-theoretic ceiling, independent of loss kind, input encoding,
Fourier bands, weight decay, or training duration — confirmed by a
non-trained kNN baseline hitting the identical number.** The likely
mechanism: honest, bias-corrected labels have `near-tie` fractions of
96.6%-99.0% (every run measured this), meaning `bestAxis` is close to
arbitrary on most views, and no amount of model capacity can "guess" an
arbitrary tie-break better than kNN already does.

**This means `goal_execution_tracker.md`'s Stage 13 row (`model1-
generalizer-trainer`, currently "🟢 Completed ... Loss Validated") is
unconfirmed on the corrected dataset**, exactly like Stage 14/M2 was — it
should carry the same caveat, not a clean "Completed." Updated as part of
this session's records (see `goal_execution_tracker.md`'s 2026-10-09 entry).

### What this changes about the plan's remaining stages

- Stage 2 (auxiliary supervised anchor): **done — ruled out.** `multi_task`
  and `hard_ce` both measured, neither beats `expected_cost`'s ceiling.
- Stage 3 (direction + log-distance + non-quaternion orientation re-encoding):
  **done — implemented, tested, measured.** Small real gain (+0.02) over the
  `p_hat`+quaternion baseline, same ceiling otherwise. Code lives in
  `dataset_preprocessor.encode_pose_direction_logdist_rot6d` /
  `quat_to_rot6d` (unit-tested) and is exercised by the standalone
  `experiment_direction_encoding.py` — not yet wired into the frozen
  `model1_generalizer.py` CLI/config system, since it did not change the
  conclusion enough to justify that wiring cost yet.
- Stage 6 (reduce Fourier bands): **done — small real gain (+0.02), same
  conclusion.**
- `learnability-baselines` (kNN + constant): **done.** kNN matches Model 1's
  ceiling almost exactly across k; constant/majority-class is far below both
  — confirming real, learnable structure exists, and that both kNN and
  Model 1 are already extracting essentially all of it under the current
  label definition.
- **The "reconcile the 0.9507 claim" question is RESOLVED, not just
  deferred** — see the dedicated section above. It was measured on
  pre-bias-fix labels (`m1_dataset_5000.nospds`, a different, now-
  unverifiable file), which `goal_execution_tracker.md` already flagged as
  invalidated for Stage 13 on 2026-10-06 but never confirmed by re-running.
  This session's stage-1 measurements ARE that confirmation.
- **`train-only-norm-stats` remains untested** — expected to be a minor
  effect given everything above; still correct to fix for hygiene, not
  expected to change the ceiling.
- **The multi-distance-specific question: tested directly, and the original
  normalization-radius hypothesis did NOT pan out either.** Ran the SAME
  direction+log-distance+rot6d encoding (which removes the single-global-
  radius squashing by construction — distance enters only as one bounded
  log-scalar) plus `hard_ce`, on `bunny_dataset_multidist.nospds`:
  **axis accuracy 0.6900 ± 0.0178 (interleaved)** — statistically the SAME
  as the original M2 run's 0.6789 ± 0.0109 (`expected_cost` + raw `p_hat`).
  Fixing the suspected normalization bug did not close the multi-distance
  gap.
- **kNN on the multi-distance dataset, both with and without distance info,
  confirms the same "Model 1 ≈ kNN" pattern found on the single-radius
  dataset:** direction-only kNN caps at 0.62-0.64 (worse — confirming
  distance DOES carry real signal here); direction+log-distance kNN caps at
  0.69-0.74 (k-dependent) — **matching Model 1's ~0.69-0.72 almost exactly,
  with the same features.** Model 1 is again tracking the information
  available in its input, not underperforming relative to it.
- **Revised conclusion:** there are now two separate, independently-confirmed
  ceilings — ~0.82-0.85 single-radius (set by near-tie label noise) and
  ~0.69-0.74 multi-distance (set by the same near-tie noise PLUS the
  genuinely harder pose-to-label mapping once distance varies 20x over the
  same ~6,000-sample budget — a sample-efficiency/task-difficulty property,
  not a normalization bug). **Neither ceiling is a bug in loss kind, input
  encoding, Fourier bands, or early stopping** — all were tested directly
  and ruled out as the primary cause on both datasets. What remains
  untested: whether MORE multi-distance training data (more views per shell,
  or more shells) narrows the 0.69-0.74 ceiling toward the 0.82-0.85 one, and
  whether a cost-regret metric (External review's closing suggestion,
  `learnability-baselines`' original intent) tells a materially different
  story than raw axis-match accuracy on either dataset.

## 7. Done When

- Stage 1's sanity check has a recorded answer (pass or fail) before any
  other stage's result is interpreted.
- At least one stage measurably improves axis accuracy on the multi-distance
  dataset, with the same 3-seed discipline as the original FAIL measurement.
- The full `m2-rerun-on-bunny` 3-seed × 2-split M2 gate is re-run with the
  winning change(s) and its result (pass or fail) is recorded honestly in a
  new dated section of `m2_gate_bunny_summary.md`.
