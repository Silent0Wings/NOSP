# Audit: M2 Rerun on Bunny Multi-Distance Evaluation

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 4: Verdict BAD (Broken or Misaligned Implementation)**
>   - *Action*: M2 Exit Gate \(\eta \ge 0.85\) failed on 6/6 runs (Mean \(\eta = -3.88 \pm 1.78\) interleaved, \(-2.84 \pm 0.56\) cap_holdout). While the measurement pipeline is fully unconfounded and verified, the trained Model 1 architecture/normalization fails the performance gate. **Halt dependent M2 integration work.** Execute root-cause remediation for input normalization in **Prioritized Action List**.

- **Date:** 2026-10-08 22:31:30 -04:00
- **Scope:** `.ignore/implementation/plan_m2_rerun_on_bunny.md`, `.ignore/benchmark_results/m2_gate_bunny_summary.md`, `tools/training/nosp_train/`, `.ignore/todo/goal_execution_tracker.md`
- **Target/Oracle:** `plan_m2_rerun_on_bunny.md`, `plan_multi_distance_orbit_sampling.md`, M2 Gate Spec (\(\eta \ge 0.85\), 3 seeds \(\times\) 2 splits, bound checkpoints, real bunny geometry)
- **Method:** Static code read, dataset fingerprint verification, 6 \(\times\) `nosp_eval` run validation, CTest & PyTest test suite runs
- **Overall verdict:** BAD (M2 Exit Gate Unmet) / GOOD (Measurement Pipeline Execution)
- **Alignment score:** 83% (5 met, 0 partial, 1 missed of 6)

## Summary
The `m2-rerun-on-bunny` task successfully executed an unconfounded evaluation of Model 1 on the Stanford Bunny multi-distance dataset (`bunny_dataset_multidist.nospds`, 6,000 views across 6 camera radii). The headroom audit confirmed the dataset is learnable (oracle headroom 1.231% over SAH). All 6 runs (3 seeds \(\times\) 2 splits) maintained 100% bound checkpoint provenance (`fingerprint: MATCH`). However, Model 1 failed the M2 exit gate on 0/6 runs, performing worse than a pose-independent constant split due to single global position-normalization squashing inner camera shell feature scales.

## Requirements Traceability

| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | Real Geometry & Multi-Distance Sampling | `plan_m2_rerun_on_bunny.md:16` | GOOD | [m2_gate_bunny_summary.md:16](file:///c:/Users/silent/Github/NOSP-/.ignore/benchmark_results/m2_gate_bunny_summary.md#L16) | 6,000 views, 6 radii (0.4x to 8x) |
| R2 | Headroom Audit Pre-check | `plan_m2_rerun_on_bunny.md:29` | GOOD | [m2_gate_bunny_summary.md:36](file:///c:/Users/silent/Github/NOSP-/.ignore/benchmark_results/m2_gate_bunny_summary.md#L36) | Oracle beats SAH by 1.231% (Learnable) |
| R3 | Checkpoint & Dataset Fingerprint Binding | `plan_m2_rerun_on_bunny.md:55` | GOOD | [m2_gate_bunny_summary.md:92](file:///c:/Users/silent/Github/NOSP-/.ignore/benchmark_results/m2_gate_bunny_summary.md#L92) | 6/6 runs verified `fingerprint: MATCH` |
| R4 | Multi-Seed Protocol (3 seeds x 2 splits) | `plan_m2_rerun_on_bunny.md:39` | GOOD | [m2_gate_bunny_summary.md:61](file:///c:/Users/silent/Github/NOSP-/.ignore/benchmark_results/m2_gate_bunny_summary.md#L61) | Seeds 1337, 2024, 7 on interleaved & cap_holdout |
| R5 | M2 Efficiency Gate (\(\eta \ge 0.85\)) | `plan_m2_rerun_on_bunny.md:4` | BAD | [m2_gate_bunny_summary.md:104](file:///c:/Users/silent/Github/NOSP-/.ignore/benchmark_results/m2_gate_bunny_summary.md#L104) | Mean \(\eta\) = -3.883 / -2.841 (Failed 0/6) |
| R6 | Execution Tracker & Ablation Record Update | `plan_m2_rerun_on_bunny.md:50` | GOOD | [goal_execution_tracker.md:39](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/goal_execution_tracker.md#L39) | Executive dashboard updated |

## Findings

### Bugs
#### B1 [High] Single Global Position Normalization Squashes Inner Shell Features — `tools/training/dataset_preprocessor.py:112` — Verified
- **What:** `compute_norm_stats` fits a single global radius across all camera distances (0.4x to 8x).
- **Trigger/Impact:** Positions for the inner 0.4x shell are squashed to ~1/20th the feature magnitude of the 8x shell in the 3D position vector consumed by the axis head, dropping axis classification accuracy from ~95% to 35-69%.
- **Fix:** Introduce per-shell radius normalization or a log-distance feature encoding for camera poses.

### Needs Work
#### W1 [Medium] Model 1 Input Feature Normalization Remediation — `tools/training/nosp_train/data.py:45`
- **Gap:** Axis prediction collapses under multi-distance camera distributions.
- **Work required:** 
  1. Add explicit log-radius / distance feature to pose encoder.
  2. Retrain Model 1 across seeds 1337, 2024, 7 on `bunny_dataset_multidist.nospds`.
  3. Re-run `nosp_eval` to check if \(\eta \ge 0.85\) is recovered.

### Good
- **Unconfounded Measurement Pipeline:** Dataset SHA-256 fingerprinting guarantees zero train/eval dataset mismatch.
- **Headroom Audit:** Productized `--group-by-radius` in `nosp_headroom_audit` reproduces expected headroom metrics cleanly.

## Prioritized Action List
1. Implement log-distance feature normalization in `dataset_preprocessor.py`.
2. Re-train Model 1 checkpoints across 3 seeds on `bunny_dataset_multidist.nospds`.
3. Re-run `export_predictions.py` and `nosp_eval` to re-evaluate the M2 gate.

## Assumptions & Limits
- Standard M2 model architecture (7D pose+quaternion features) was evaluated without hyperparameter tuning beyond normalization adjustments.
