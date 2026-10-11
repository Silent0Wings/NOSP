# G1c curvature headroom

| mesh | S_plane* | S_curve_view | S_ceil | delta pp | P med / p95 / p99 | status |
|---|---|---|---|---|---|---|
| bunny | 0.0209 | 0.0455 | 0.4503 | 1.64 | 0.00221 / 0.00244 / 0.00245 | |
| dragon_res4 | 0.0319 | 0.1758 | 0.6628 | 14.23 | 0.00218 / 0.00243 / 0.00245 | |

G1c (quick): FAIL -- every mesh must satisfy median_delta_pp >= 10 and median_P_curve <= 0.0025 and p95_P_curve <= 0.02 and p99_P_curve <= 0.05 and median_S_curve_view >= 0.15 (required: bunny, dragon_res4): 1/2 pass; required unit(s) failed: ['bunny']
Quick mode: wiring only, never a verdict (rule 5).
