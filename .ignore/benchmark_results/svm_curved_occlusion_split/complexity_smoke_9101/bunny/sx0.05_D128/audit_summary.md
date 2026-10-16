# G1c curvature headroom audit

Status: **not reached (smoke / ungated run)**

| Row (median over 256 views, B = 0.0025) | value |
|---|---|
| S_plane* (planar depth oracle) | 0.0403098 |
| S_curve_view (per-view curved fit, exact tau*) | 0.117017 |
| S_ceil(B) (any per-unit rule) | 0.195666 |
| delta S_curve - S_plane (pp) | 6.58735 |
| P_curve median / p95 / p99 | 0.00239232 / 0.00249061 / 0.00249693 |
| J plane / curve | 0.566054 / 0.715831 |
| S_lossless | not computed (U3 CpuHiZ) |

Field: D = 128, sigma_x = 0.05, units = triangle.
