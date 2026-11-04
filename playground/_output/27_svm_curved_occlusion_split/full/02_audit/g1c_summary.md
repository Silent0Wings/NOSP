# G1c curvature headroom

| mesh | S_plane* | S_curve_view | S_ceil | delta pp | P med / p95 / p99 | status |
|---|---|---|---|---|---|---|
| bunny | 0.0396 | 0.1148 | 0.1959 | 6.93 | 0.00241 / 0.00249 / 0.00250 | |
| dragon_res4 | 0.0340 | 0.2543 | 0.3669 | 21.09 | 0.00245 / 0.00250 / 0.00250 | |

G1c (full): FAIL -- every mesh must satisfy median_delta_pp >= 10 and median_P_curve <= 0.0025 and p95_P_curve <= 0.02 and p99_P_curve <= 0.05 and median_S_curve_view >= 0.15 (required: bunny, dragon_res4): 1/2 pass; required unit(s) failed: ['bunny']
