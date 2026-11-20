# Ray-grid sensitivity (`ray-grid-sensitivity`)

Mesh: C:\Users\Gica\Github_Clones\NOSP-\external/3d/bunny.obj.txt (4968 triangles). Poses: 36. Axis family only (3 x 51 candidates, argmin of OptimalSliceEvaluator at each grid). Reference grid = M 64. Regret = (cost of this grid's pick - cost of the reference pick) / cost of the reference pick, both read from the REFERENCE grid's cost vector; the CI is a percentile bootstrap over poses (95%). `near-tie` = the reference label's second best is within 1% of its best (a different argmin there is expected, not a defect).

| grid M | poses | exact argmin agree | axis agree | exact agree (non-tie refs) | near-tie refs | mean abs offset delta | regret mean [95% CI] | regret p95 | regret max | excluded (ref +inf) |
|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| 16 | 36 | 0.00% | 44.44% | n/a | 36 | 0.2261 | 0.01208 [0.00898, 0.01574] | 0.0335 | 0.0495 | 0 |
| 32 | 36 | 11.11% | 44.44% | n/a | 36 | 0.2156 | 0.01031 [0.00848, 0.01211] | 0.0205 | 0.0211 | 0 |
| 64 | 36 | 100.00% | 100.00% | n/a | 36 | 0.0000 | 0.00000 [0.00000, 0.00000] | 0.0000 | 0.0000 | 0 |

Pairwise exact-argmin agreement (rows x columns):

| M | 16 | 32 | 64 |
|---:|---:|---:|---:|
| 16 | 100.00% | 0.00% | 0.00% |
| 32 | 0.00% | 100.00% | 11.11% |
| 64 | 0.00% | 11.11% | 100.00% |

Conclusion (fill after the RUN): the label is stable if the exact agreement of the smaller grids with M 64 is high or its disagreements are near-ties with regret close to 0; a large regret at M 16 means the 16-ray label is not safe to train on.

Result (filled 2026-11-20 from the table above): the 16- and 32-ray labels rarely pick the exact same split as 64 rays (0 % and 11 % exact agreement), but every reference pose is a near-tie, and the cost of the smaller grid's pick is small: mean regret 1.2 % of C_SAH at M 16 (CI 0.9 to 1.6 %, worst 5 %) and 1.0 % at M 32 (CI 0.8 to 1.2 %, worst 2.1 %). The 32-ray label is safe to train on; the 16-ray label costs about 1 % more on average and up to 5 % on single poses.
