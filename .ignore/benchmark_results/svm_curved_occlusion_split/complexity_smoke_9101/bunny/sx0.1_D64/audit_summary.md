# G1c curvature headroom audit

Status: **not reached (smoke / ungated run)**

| Row (median over 256 views, B = 0.0025) | value |
|---|---|
| S_plane* (planar depth oracle) | 0.0403098 |
| S_curve_view (per-view curved fit, exact tau*) | 0.105282 |
| S_ceil(B) (any per-unit rule) | 0.195666 |
| delta S_curve - S_plane (pp) | 5.88 |
| P_curve median / p95 / p99 | 0.00239739 / 0.00248903 / 0.00249924 |
| J plane / curve | 0.566054 / 0.733383 |
| S_lossless | not computed (U3 CpuHiZ) |

Field: D = 64, sigma_x = 0.1, units = triangle.
