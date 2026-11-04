# Idea 33 summary (full run): Gaussian splat view culling

**Scope.** Measured on bunny-derived splats at 256^2 and fov 45 deg. Bunny surface splats are opaque thin discs; G1 on the bunny does not support a claim about real 3DGS captures.

**Verdict (G2/G3, deciding): FAIL.** at least one method must satisfy frac_views_at_g2_psnr >= 0.99 and min_psnr_db >= 35 and mean_eta >= 0.7 and key_reduction_vs_b0 >= 0.15 and beats_b1_teleport >= 1: 0/2 pass

G1 headroom (pre-check): PASS. at least one family must satisfy mean_reduction_splats >= 0.25 and mean_reduction_keys >= 0.25: 2/2 pass

eta = (b0_frustum keys - method keys) / (b0_frustum keys - oracle_scalar keys), per view, mean over views where the oracle removes keys. Reductions in keys are aggregate over the held-out views.

## G2 / G3 per predictor head

| method | views at >= 40 dB | min PSNR (dB) | mean eta | key reduction vs b0 | fewer keys than b1_teleport | pass |
|---|---:|---:|---:|---:|---|---|
| pred_scalar | 0.9862 | 37.708 | 0.5245 | 0.1718 | no | no |
| pred_grid | 0.9614 | 34.971 | 0.5689 | 0.1538 | no | no |

## Methods (held-out views)

b1_ring reuses the oracle cutoff of the nearest other held-out view (position + target), a nearest-pose baseline rather than a rendered ring path. It is reported and not gated. A rendered ring pose set is a recorded follow-up.

| method | mean PSNR | median | p05 | min | views >= 40 dB | tile keys (sum) | key red. vs b0 | mean eta |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| full | 200.00 | 200.00 | 200.00 | 200.00 | 1.0000 | 33742075 | 0.0000 | 0.0000 |
| b0_frustum | 200.00 | 200.00 | 200.00 | 200.00 | 1.0000 | 33742075 | 0.0000 | 0.0000 |
| oracle_scalar | 41.81 | 40.65 | 40.06 | 40.01 | 1.0000 | 23814561 | 0.2942 | 1.0000 |
| pred_scalar | 76.57 | 57.82 | 41.94 | 37.71 | 0.9862 | 27944390 | 0.1718 | 0.5245 |
| pred_grid | 76.66 | 59.73 | 40.86 | 34.97 | 0.9614 | 28551752 | 0.1538 | 0.5689 |
| b1_ring (nearest other held-out view by position + target; not a rendered ring path) | 45.64 | 40.67 | 33.58 | 27.78 | 0.5592 | 23913683 | 0.2913 | 1.1731 |
| b1_teleport (random previous view) | 57.49 | 40.47 | 28.44 | 21.30 | 0.5124 | 23661057 | 0.2988 | 1.3970 |

Held-out views: 363. Teleport check: 363 b1_teleport rows (passed: True).

## G1 headroom per family x distance x density

| family | distance shell | density (splats) | views | mean red. splats | mean red. keys |
|---|---|---:|---:|---:|---:|
| grid | 0 | 50000 | 512 | 0.3580 | 0.3470 |
| grid | 1 | 50000 | 512 | 0.3710 | 0.3604 |
| grid | 2 | 50000 | 512 | 0.4279 | 0.4099 |
| scalar | 0 | 50000 | 512 | 0.2272 | 0.2289 |
| scalar | 1 | 50000 | 512 | 0.2713 | 0.2732 |
| scalar | 2 | 50000 | 512 | 0.3474 | 0.3445 |
