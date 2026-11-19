# G1c curvature headroom audit

Status: **not reached (smoke / ungated run)**

| Row (median over 16 views, B = 0.0025) | value |
|---|---|
| S_plane* (planar depth oracle) | 0.0319166 |
| S_curve_view (per-view curved fit, exact tau*) | 0.175811 |
| S_ceil(B) (any per-unit rule) | 0.662786 |
| delta S_curve - S_plane (pp) | 14.2298 |
| P_curve median / p95 / p99 | 0.00217601 / 0.00243404 / 0.00245048 |
| J plane / curve | 0.266108 / 0.501365 |
| S_lossless | not computed (U3 CpuHiZ) |

Field: D = 64, sigma_x = 0.15, units = triangle.
