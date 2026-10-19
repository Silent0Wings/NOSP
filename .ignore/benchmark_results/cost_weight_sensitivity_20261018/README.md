# Cost-weight sensitivity of the partitioner-gradient labels (2026-10-18)

**Entry:** oracle-integrity `cost-weight-sensitivity-and-calibration`, sweep half.
**Producer:** `python tools/bench/cost_weight_sweep.py --collection playground/_output/10_partitioner_gradient_whole_view/full/01_collect/whole-view_both --out whole_view.md` (0.6 s; re-derives labels from the stored raw counters, nothing is re-collected).
**Check:** at the recorded weights (Ci/Ct 1.2, Co/Cn 1.0) the tool reproduces idea 10's tournament exactly: W_cull pooled 0.8362 %, best level 5.0172 %, and W_ray 0 %.

## Result (idea 10, whole view: 6144 poses, 6 slots)

| r (W_ray: Ci/Ct, W_cull: Co/Cn) | W_ray flips | W_ray pooled gain | W_cull flips | **W_cull pooled gain** | W_cull best level |
|---:|---:|---:|---:|---:|---:|
| 0.50 | 99.74 % | 0.0000 % | 9.10 % | 0.0384 % | 0.2302 % |
| 0.75 | 3.94 % | 0.0003 % | 3.66 % | 0.3981 % | 2.3887 % |
| 1.00 | 0.18 % | 0.0000 % | 0 (recorded) | **0.8362 %** | 5.0172 % |
| 1.20 | 0 (recorded) | 0.0000 % | 2.34 % | **1.1396 %** | 6.8376 % |
| 1.50 | 0.00 % | 0.0000 % | 4.09 % | 1.4997 % | 8.9981 % |
| 2.00 | 0.00 % | 0.0000 % | 5.42 % | 1.9049 % | 11.4294 % |
| 3.00 | 0.00 % | 0.0000 % | 7.70 % | 2.3433 % | 14.0600 % |

Full 11-ratio tables are in `whole_view.md`.

## Reading (bounded to this scope)

- **W_ray: robust.** The per-pose oracle gains nothing over the best single structure at any Ci/Ct from 0.5 to 3.0 (max 0.0155 % on one level). Idea 10's ray FAIL does not depend on the weights.
- **W_cull: weight-sensitive.** Idea 10's gate (pooled net gain ≥ 1 %) FAILs at the recorded Co/Cn = 1.0 (0.8362 %), but would PASS at every Co/Cn ≥ 1.2 in the sweep (1.14–2.34 %). The verdict therefore rests on an uncalibrated weight.
- The calibration half is below (§ Calibration). Summary: **in measured time, idea 10's FAIL stands for both workloads** on the timed poses.

## Calibration: measured kernel time (2026-10-18)

**Producer:** `build/bin/nosp_cost_calibration.exe --out calibration_full` (new tool `src/tools/CostCalibrationMain.cpp`; refuses to time on battery).
- Setup: idea 10's bunny, bucket (6 slots), poses (6 levels; 8 poses per level sampled = 48 poses), 64×64 rays.
- Each (pose, slot) is timed with the non-counting kernel, warmed, as the median of 25 batches. Counts come from one counting run.
- AC power at start and end. Two full runs: 189 s and 220 s.
- Files: `calibration_full/calibration.json` (fits) and `calibration_full/samples.csv` (all 576 samples).

**1. The linear proxy cannot be calibrated to one ratio.**

| fit (288 samples per workload) | run 1 | run 2 |
|---|---:|---:|
| W_ray Ci/Ct, through origin (R²) | 1.43 (0.9985) | 1.40 (0.9931) |
| W_ray Ci/Ct, with intercept | 2.00 | 2.09 |
| W_cull Co/Cn, through origin (R²) | 0.47 (0.59) | 0.49 (0.62) |
| W_cull Co/Cn, with intercept | 0.96 | 0.84 |

- **Pooled fits are dominated by between-structure differences.**
- **Per-structure fits are ill-conditioned:** for W_cull the full-frustum object count is nearly constant (4744–4968 of 4968), which gives negative ns/node; for W_ray the per-structure ratios range from 0.02 to 2.9.
- **Both cull fits are below 1.2,** the ratio at which idea 10 would flip, so the measured weights do not support a PASS.

**2. Idea 10's metric in measured time** (per-pose fastest structure vs the one fastest-overall structure, same 48 poses):

| workload | global best by time | pooled gain | per-pose winner = proxy winner |
|---|---|---:|---:|
| W_ray | flatbvh-sah-leaf4 | 0.66 % | 33 / 48 |
| W_cull | bruteforce (fastest on every pose) | **0.000 %** | 42 / 48 |

**3. Noise floor:** slots 4 and 5 are identical trees (same counts on every pose). Picking the faster of the two "gains" 1.6–6.4 % per level from timing noise alone.
- The W_ray per-level time gains at the far levels 3 / 4 / 5 (3.9 / 8.1 / 22.6 %, on sub-millisecond totals) are therefore not distinguishable from noise.
- Levels 0–2 (large, stable totals) have one consistent winner and about 0 % gain.

**Reading (bounded to these 48 poses):**
- In measured time, W_cull has no per-pose gain (brute force wins everywhere), and W_ray has none above the noise floor.
- Idea 10's FAIL is supported for both workloads. The proxy's 0.84 % W_cull gain does not exist in wall time.
- A time-based gate would need far more repeats, or per-pose interleaved timing, to beat the 1.6–6.4 % noise floor.
