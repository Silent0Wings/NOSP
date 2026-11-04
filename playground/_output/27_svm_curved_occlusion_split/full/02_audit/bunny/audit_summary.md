# G1c curvature headroom audit

Status: **not reached (smoke / ungated run)**

| Row (median over 2048 views, B = 0.0025) | value |
|---|---|
| S_plane* (planar depth oracle) | 0.039633 |
| S_curve_view (per-view curved fit, exact tau*) | 0.114836 |
| S_ceil(B) (any per-unit rule) | 0.19585 |
| delta S_curve - S_plane (pp) | 6.93364 |
| P_curve median / p95 / p99 | 0.00241049 / 0.00249385 / 0.00249898 |
| J plane / curve | 0.570671 / 0.840801 |
| S_lossless | not computed (U3 CpuHiZ) |

Field: D = 256, sigma_x = 0.15, units = triangle.
