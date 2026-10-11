# G1c curvature headroom audit

Status: **not reached (smoke / ungated run)**

| Row (median over 16 views, B = 0.0025) | value |
|---|---|
| S_plane* (planar depth oracle) | 0.0208798 |
| S_curve_view (per-view curved fit, exact tau*) | 0.0455293 |
| S_ceil(B) (any per-unit rule) | 0.450283 |
| delta S_curve - S_plane (pp) | 1.64091 |
| P_curve median / p95 / p99 | 0.00221286 / 0.00243734 / 0.00245227 |
| J plane / curve | 0.374655 / 0.433155 |
| S_lossless | not computed (U3 CpuHiZ) |

Field: D = 64, sigma_x = 0.15, units = triangle.
