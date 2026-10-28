# Idea 33 summary (quick run): Gaussian splat view culling

**Scope.** Measured on bunny-derived splats at 256^2 and fov 45 deg. Bunny surface splats are opaque thin discs; G1 on the bunny does not support a claim about real 3DGS captures.

**Verdict (G2/G3, deciding): FAIL.** at least one method must satisfy frac_views_at_g2_psnr >= 0.99 and min_psnr_db >= 35 and mean_eta >= 0.7 and key_reduction_vs_b0 >= 0.15 and beats_b1_teleport >= 1: 0/2 pass

G1 headroom (pre-check): PASS. at least one family must satisfy mean_reduction_splats >= 0.25 and mean_reduction_keys >= 0.25: 1/2 pass

eta = (b0_frustum keys - method keys) / (b0_frustum keys - oracle_scalar keys), per view, mean over views where the oracle removes keys. Reductions in keys are aggregate over the held-out views.

## G2 / G3 per predictor head

| method | views at >= 40 dB | min PSNR (dB) | mean eta | key reduction vs b0 | fewer keys than b1_teleport | pass |
|---|---:|---:|---:|---:|---|---|
| pred_scalar | 1.0000 | 200.000 | 0.0000 | 0.0000 | no | no |
| pred_grid | 1.0000 | 200.000 | 0.0000 | 0.0000 | no | no |

## Methods (held-out views)

b1_ring is a teleport-like baseline (the previous held-out prediction row), not a smooth camera path. It is reported and not gated. The smooth-path B1 comparison is a recorded follow-up.

| method | mean PSNR | median | p05 | min | views >= 40 dB | tile keys (sum) | key red. vs b0 | mean eta |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| full | 200.00 | 200.00 | 200.00 | 200.00 | 1.0000 | 39557 | 0.0000 | 0.0000 |
| b0_frustum | 200.00 | 200.00 | 200.00 | 200.00 | 1.0000 | 39557 | 0.0000 | 0.0000 |
| oracle_scalar | 85.48 | 49.03 | 43.92 | 43.84 | 1.0000 | 33419 | 0.1552 | 1.0000 |
| pred_scalar | 200.00 | 200.00 | 200.00 | 200.00 | 1.0000 | 39557 | 0.0000 | 0.0000 |
| pred_grid | 200.00 | 200.00 | 200.00 | 200.00 | 1.0000 | 39557 | 0.0000 | 0.0000 |
| b1_ring (previous held-out prediction row; teleport-like, not a smooth ring path) | 119.97 | 124.29 | 33.88 | 31.29 | 0.7500 | 33742 | 0.1470 | 0.9175 |
| b1_teleport (random previous view) | 125.30 | 133.51 | 39.11 | 34.18 | 0.7500 | 37694 | 0.0471 | 0.0356 |

Held-out views: 4. Teleport check: 4 b1_teleport rows (passed: True).

## G1 headroom per family x distance x density

| family | distance shell | density (splats) | views | mean red. splats | mean red. keys |
|---|---|---:|---:|---:|---:|
| grid | 0 | 4999 | 16 | 0.2949 | 0.2603 |
| scalar | 0 | 4999 | 16 | 0.1601 | 0.1566 |
