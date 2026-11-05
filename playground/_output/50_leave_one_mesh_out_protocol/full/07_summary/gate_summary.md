# 50_leave_one_mesh_out_protocol - gate summary (full run)

meshes: ['bunny', 'elongated_diagonal', 'high_depth_complexity', 'curved_torus', 'ellipsoid_cluster']  
seeds: [1337, 7, 42]  
views per mesh: 240, rays: 64, predicted levels: 2, epochs: 60  
training views per training mesh: 180; never trained on any mesh: 60  
gate: for every held-out mesh x seed: pooled depth-2 model cost / pooled depth-2 heuristic cost on the held-out mesh < 1.0  
PROVISIONAL: the gate's threshold awaits owner confirmation, and this protocol binds no other idea.

**Verdict: FAIL - 3/15 held-out mesh x seed units pass**

| held-out mesh | seed | model / heuristic (GATE) | same, never-seen directions only | model / label tree | views improved | axis accuracy, held-out mesh | axis accuracy, training meshes' held-out views |
|:---|---:|---:|---:|---:|---:|---:|---:|
| bunny | 1337 | 0.96809 | 0.96802 | 0.99048 | 146 / 240 | 0.4369 | 0.5648 |
| bunny | 7 | 1.25017 | 1.21413 | 1.27909 | 39 / 240 | 0.2655 | 0.5378 |
| bunny | 42 | 1.00792 | 0.99984 | 1.03124 | 164 / 240 | 0.4161 | 0.5545 |
| elongated_diagonal | 1337 | 5.29212 | 5.37642 | 5.19161 | 0 / 240 | 0.2200 | 0.5728 |
| elongated_diagonal | 7 | 5.64545 | 5.68677 | 5.53824 | 0 / 240 | 0.2226 | 0.5605 |
| elongated_diagonal | 42 | 5.65138 | 5.68782 | 5.54405 | 0 / 240 | 0.2022 | 0.5807 |
| high_depth_complexity | 1337 | 0.94170 | 0.96847 | 1.04186 | 121 / 240 | 0.7039 | 0.4868 |
| high_depth_complexity | 7 | 1.15317 | 1.13761 | 1.27581 | 49 / 240 | 0.5273 | 0.4848 |
| high_depth_complexity | 42 | 0.89521 | 0.90453 | 0.99042 | 121 / 240 | 0.7611 | 0.4787 |
| curved_torus | 1337 | 1.42421 | 1.44655 | 1.08193 | 15 / 240 | 0.4030 | 0.5878 |
| curved_torus | 7 | 1.58781 | 1.56500 | 1.20621 | 16 / 240 | 0.4321 | 0.5468 |
| curved_torus | 42 | 1.41152 | 1.41850 | 1.07229 | 19 / 240 | 0.4166 | 0.5762 |
| ellipsoid_cluster | 1337 | 1.13418 | 1.14864 | 0.94484 | 35 / 240 | 0.4725 | 0.5725 |
| ellipsoid_cluster | 7 | 1.20904 | 1.21687 | 1.00721 | 37 / 240 | 0.4731 | 0.5586 |
| ellipsoid_cluster | 42 | 1.22213 | 1.23157 | 1.01811 | 46 / 240 | 0.4934 | 0.5841 |

The gate pools every view of the held-out mesh. A view index is the same camera direction on every mesh, so the views the recipe's split keeps out of training were never seen in any mesh; that column is the stricter reading, and it decides nothing. Axis accuracy compares with the labeler's own axis.

## Against SAH (reported, not gated)

| held-out mesh | seed | model / SAH | degenerate views |
|:---|---:|---:|---:|
| bunny | 1337 | 1.02473 | 0 / 240 |
| bunny | 7 | 1.04974 | 0 / 240 |
| bunny | 42 | 1.03753 | 0 / 240 |
| elongated_diagonal | 1337 | 1.46861 | 216 / 240 |
| elongated_diagonal | 7 | 1.46372 | 240 / 240 |
| elongated_diagonal | 42 | 1.50943 | 240 / 240 |
| high_depth_complexity | 1337 | 1.59514 | 10 / 240 |
| high_depth_complexity | 7 | 1.84017 | 39 / 240 |
| high_depth_complexity | 42 | 1.59231 | 0 / 240 |
| curved_torus | 1337 | 1.07387 | 0 / 240 |
| curved_torus | 7 | 1.11511 | 0 / 240 |
| curved_torus | 42 | 1.06371 | 0 / 240 |
| ellipsoid_cluster | 1337 | 1.02583 | 0 / 240 |
| ellipsoid_cluster | 7 | 1.02531 | 0 / 240 |
| ellipsoid_cluster | 42 | 1.03218 | 0 / 240 |

**The gate does not compare against SAH**, so a PASS with model / SAH above 1.0 means the model beat the longest-axis heuristic and still cost more than a plain SAH tree. These costs are nosp_pred_eval's: the predicted levels, then SAH below them. The gate's costs are nosp_recursive_eval's, which stops at the predicted levels, so the two columns do not compare with each other. nosp_pred_eval ran as a forensic run, because a held-out mesh is by design not what the model trained on. A degenerate view has a refused split, or none: SAH from that node down.
