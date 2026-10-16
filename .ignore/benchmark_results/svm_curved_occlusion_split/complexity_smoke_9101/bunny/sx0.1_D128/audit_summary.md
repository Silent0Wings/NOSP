# G1c curvature headroom audit

Status: **not reached (smoke / ungated run)**

| Row (median over 256 views, B = 0.0025) | value |
|---|---|
| S_plane* (planar depth oracle) | 0.0403098 |
| S_curve_view (per-view curved fit, exact tau*) | 0.111857 |
| S_ceil(B) (any per-unit rule) | 0.195666 |
| delta S_curve - S_plane (pp) | 7.00359 |
| P_curve median / p95 / p99 | 0.00239609 / 0.00249241 / 0.00249817 |
| J plane / curve | 0.566054 / 0.79027 |
| S_lossless | not computed (U3 CpuHiZ) |

Field: D = 128, sigma_x = 0.1, units = triangle.
