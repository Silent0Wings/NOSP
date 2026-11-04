# G1c curvature headroom audit

Status: **not reached (smoke / ungated run)**

| Row (median over 2048 views, B = 0.0025) | value |
|---|---|
| S_plane* (planar depth oracle) | 0.0339825 |
| S_curve_view (per-view curved fit, exact tau*) | 0.25431 |
| S_ceil(B) (any per-unit rule) | 0.366862 |
| delta S_curve - S_plane (pp) | 21.0895 |
| P_curve median / p95 / p99 | 0.00244583 / 0.00249545 / 0.00249921 |
| J plane / curve | 0.420186 / 0.816894 |
| S_lossless | not computed (U3 CpuHiZ) |

Field: D = 256, sigma_x = 0.15, units = triangle.
