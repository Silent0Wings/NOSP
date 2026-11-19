# Idea 27 summary

G2c: FAIL -- every mesh x split x seed must satisfy median_P_cond <= 0.0025 and p95_P_cond <= 0.02 and p99_P_cond <= 0.05 and median_S_cond >= 0.15 and S_minus_plane >= 0 and S_minus_knn >= 0: 0/4 pass

Later phases (context, not the verdict): G-Q parity NOT_REACHED; G-Q time (context, A4) NOT_REACHED; G3c NOT_REACHED; G-U3 counts NOT_REACHED; G-U3 GPU NOT_REACHED; G-U4 NOT_REACHED

| phase | stage | verdict | detail |
|---|---|---|---|
| G1c | 02_audit | FAIL | every mesh must satisfy median_delta_pp >= 10 and median_P_curve <= 0.0025 and p95_P_curve <= 0.02 and p99_P_curve <= 0.05 and median_S_curve_view >= 0.15 (required: bunny, dragon_res4): 1/2 pass; required unit(s) failed: ['bunny'] |
| G3c-pre (ROC-AUC) | 05_eval | FAIL | lowest median ROC-AUC 0.716 over 4 runs (floor 0.9) |
| G-Q parity | 06_query | NOT_REACHED | primary workload dragon_res1 has no trained field: meshes = bunny,dragon_res4 (owner decision: add it to the meshes parameter to label and train it) |
| G-Q time (context, A4) | 06_query | NOT_REACHED | primary workload dragon_res1 has no trained field: meshes = bunny,dragon_res4 (owner decision: add it to the meshes parameter to label and train it) |
| G3c | 07_bench | NOT_REACHED | primary workload dragon_res1 has no trained field: meshes = bunny,dragon_res4 (owner decision: add it to the meshes parameter to label and train it) |
| G-U3 counts | 08_occluders | NOT_REACHED | G3c-pre FAIL: lowest median ROC-AUC 0.716 over 4 runs (floor 0.9) |
| G-U3 GPU | 08_occluders | NOT_REACHED | primary workload dragon_res1 has no trained field: meshes = bunny,dragon_res4 (owner decision: add it to the meshes parameter to label and train it) |
| G-U4 | 09_envelope | NOT_REACHED | primary workload dragon_res1 has no trained field: meshes = bunny,dragon_res4 (owner decision: add it to the meshes parameter to label and train it) |

| run | S_cond | P med / p95 / p99 | S_plane* | S_knn1 / 8 | S_ceil | AUC |
|---|---|---|---|---|---|---|
| bunny/cap/s1337 | 0.2746 | 0.02633 / 0.05406 / 0.05541 | 0.1649 | 0.2669 / 0.2265 | 0.2951 | 0.875 |
| bunny/wedge/s1337 | 0.1798 | 0.01076 / 0.06230 / 0.07849 | 0.1079 | 0.2313 / 0.1654 | 0.2951 | 0.826 |
| dragon_res4/cap/s1337 | 0.0115 | 0.00000 / 0.00031 / 0.00045 | 0.0603 | 0.2989 / 0.2759 | 0.3477 | 0.734 |
| dragon_res4/wedge/s1337 | 0.0029 | 0.00000 / 0.00394 / 0.00449 | 0.0520 | 0.2890 / 0.2225 | 0.3120 | 0.716 |
