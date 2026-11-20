# Orientation ablation (`orientation-ablation`)

Mesh: C:\Users\Gica\Github_Clones\NOSP-\external/3d/bunny.obj.txt (4968 triangles). Poses: 180. Ray grid M 32 (PlaneRetentionProbe, jitter seed 0). Every arm is a ONE-LEVEL root split followed by SAH, traced on the same rays with the composite cost Ct*boxTests + Ci*triTests.

* `axis`: the best of the 153 axis-aligned candidates at that pose (oracle).
* `pca`: one pose-independent plane, normal = principal axis of the triangle-centroid covariance, offset at the median centroid projection (normal -0.6587 0.7382 -0.1457, d 0.08048).
* `depth_oracle`: the best view-aligned depth plane at that pose (oracle). This is the CEILING of a neural-oriented split (Model 3 predicts this slider); a trained model's plane can only cost more. A trained-model arm is not wired.

Cost ratio = cost / C_SAH (lower is better). `delta vs axis` = paired mean of (cost - axis cost) / C_SAH, negative = better than axis-aligned. CIs are percentile bootstraps over poses (95%). `wins` = poses where the arm is strictly cheapest of axis / pca / depth_oracle.

| arm | poses | cost / C_SAH [95% CI] | delta vs axis [95% CI] | wins |
|---|---:|---|---|---:|
| sah | 180 | 1.0000 [1.0000, 1.0000] | 0.01832 [0.01709, 0.01958] | - |
| axis | 180 | 0.9817 [0.9805, 0.9830] | 0.00000 [0.00000, 0.00000] | 180 |
| pca | 180 | 1.1273 [1.1187, 1.1358] | 0.14563 [0.13658, 0.15429] | 0 |
| depth_oracle | 180 | 1.0633 [1.0611, 1.0655] | 0.08159 [0.07935, 0.08363] | 0 |

Conclusion (fill after the RUN): oriented splits are worth their cost only if `delta vs axis` of `pca` and `depth_oracle` has a CI entirely below 0; a PCA CI that straddles 0 means the principal axis adds nothing over the axis-aligned oracle on this mesh.

Result (filled 2026-11-20 from the table above): oriented splits do NOT earn their cost on this mesh. Both CIs lie entirely ABOVE 0: the principal-axis plane costs 14.6 % of C_SAH more than the axis-aligned oracle (CI 13.7 to 15.4 %), and even the view-aligned depth oracle, the ceiling of any learned oriented split, costs 8.2 % more (CI 7.9 to 8.4 %). The axis-aligned oracle wins all 180 poses.
