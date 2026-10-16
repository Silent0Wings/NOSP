# Runtime replay on the bunny (2026-10-15)

Tool: `nosp_runtime_replay` (runtime-inference-replay-runner). Fixed gating order: refit gate -> PredictionCache -> inference -> SplitStabilizer -> rebuild.
Each frame scores the live tree and the SAH tree on the SAME 32x32 rays. There are 300 frames per path at a simulated 60 Hz.
Timing columns are omitted here. The machine was on AC power (BatteryStatus 2), but the run was not a controlled benchmark (not serial, not on a quiet machine), so no wall-clock claim is made; the raw times are in `*_timing.csv`.

**Model:** `build/runtime_replay/model1_bunny.onnx`.
- Trained by `train_model1.py` for 10 epochs on the cached 1000-view, 6-shell bunny dataset (`bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`).
- Bound: `nosp.dataset_sha256` 6fd9d151...; stamped with `nosp.pose_features=p_hat_quat7` and its normalization.
- It runs through the new runtime `Pose7` encoder (runtime-encoder-parity, owner decision 2026-10-15).
- It is NOT the M2 rerun model (`m2-rerun-on-bunny`). It is a short training to exercise the runtime path.

## With cache + stabilizer (the runtime configuration)

| path | frames | gate open | inferences | inferences/frame | cache hits | hit rate | rebuilds | rebuilds/s | suppressed | mean C/C_SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| static | 300 | 1 | 1 | 0.0033 | 0 | 0.000 | 1 | 0.20 | 0 | 1.00848 |
| slow_orbit | 300 | 12 | 12 | 0.0400 | 0 | 0.000 | 1 | 0.20 | 11 | 1.00193 |
| fast_orbit | 300 | 150 | 63 | 0.2100 | 87 | 0.580 | 1 | 0.20 | 149 | 1.01315 |
| jitter | 300 | 1 | 1 | 0.0033 | 0 | 0.000 | 1 | 0.20 | 0 | 1.00883 |
| revisit | 300 | 42 | 22 | 0.0733 | 20 | 0.476 | 1 | 0.20 | 41 | 1.00656 |
| teleport | 300 | 15 | 6 | 0.0200 | 9 | 0.600 | 1 | 0.20 | 14 | 1.00512 |

## Cache only (stabilizer off)

| path | frames | gate open | inferences | inferences/frame | cache hits | hit rate | rebuilds | rebuilds/s | suppressed | mean C/C_SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| static | 300 | 1 | 1 | 0.0033 | 0 | 0.000 | 1 | 0.20 | 0 | 1.00848 |
| slow_orbit | 300 | 12 | 12 | 0.0400 | 0 | 0.000 | 12 | 2.40 | 0 | 1.00764 |
| fast_orbit | 300 | 150 | 63 | 0.2100 | 87 | 0.580 | 150 | 30.00 | 0 | 1.01549 |
| jitter | 300 | 1 | 1 | 0.0033 | 0 | 0.000 | 1 | 0.20 | 0 | 1.00883 |
| revisit | 300 | 42 | 22 | 0.0733 | 20 | 0.476 | 42 | 8.40 | 0 | 1.01333 |
| teleport | 300 | 15 | 6 | 0.0200 | 9 | 0.600 | 15 | 3.00 | 0 | 1.00375 |

## Reading

- **Inference cadence.** It is set by the refit gate (position delta > 0.25 R or direction > 15 deg) and the cache:
  - a static or jittering camera infers once in 300 frames;
  - the revisit return leg is served entirely from the cache (20 hits, 0 inferences);
  - the fast orbit needs 63 inferences and gets 87 cache hits.
- **What the model predicts.** Axis 0 at t of about 0.36 on almost every inference, so it is close to a constant. The stabilizer's 0.02 offset deadband therefore suppresses every rebuild after the first: 1 rebuild per path, against 150 on the fast orbit without it.
- **Cost against SAH.** The live tree costs MORE than SAH on every path (mean C/C_SAH 1.0019 to 1.0155). This short-trained Model 1 does not beat SAH at runtime on the bunny, which matches the playground's quick-data finding that root-only splits rarely do.
