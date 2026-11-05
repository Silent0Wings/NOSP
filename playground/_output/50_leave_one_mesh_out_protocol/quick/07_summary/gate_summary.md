# 50_leave_one_mesh_out_protocol - gate summary (quick run)

meshes: ['bunny', 'elongated_diagonal', 'high_depth_complexity', 'curved_torus', 'ellipsoid_cluster']  
seeds: [1337, 7]  
views per mesh: 24, rays: 16, predicted levels: 2, epochs: 4  
training views per training mesh: 18; never trained on any mesh: 6  
gate: for every held-out mesh x seed: pooled depth-2 model cost / pooled depth-2 heuristic cost on the held-out mesh < 1.0  
PROVISIONAL: the gate's threshold awaits owner confirmation, and this protocol binds no other idea.

**Verdict: FAIL - 0/10 held-out mesh x seed units pass**

| held-out mesh | seed | model / heuristic (GATE) | same, never-seen directions only | model / label tree | views improved | axis accuracy, held-out mesh | axis accuracy, training meshes' held-out views |
|:---|---:|---:|---:|---:|---:|---:|---:|
| bunny | 1337 | 2.71108 | 2.87699 | 2.73612 | 0 / 24 | 0.3929 | 0.4390 |
| bunny | 7 | 2.15322 | 2.39804 | 2.17311 | 1 / 24 | 0.4107 | 0.4878 |
| elongated_diagonal | 1337 | 5.73737 | 5.56411 | 5.15868 | 0 / 24 | 0.1565 | 0.5145 |
| elongated_diagonal | 7 | 5.72958 | 5.54961 | 5.15167 | 0 / 24 | 0.1391 | 0.5290 |
| high_depth_complexity | 1337 | 1.44204 | 1.39824 | 1.59629 | 0 / 24 | 0.1266 | 0.3288 |
| high_depth_complexity | 7 | 1.60844 | 1.68644 | 1.78049 | 0 / 24 | 0.0000 | 0.3493 |
| curved_torus | 1337 | 2.72443 | 2.39368 | 1.91342 | 0 / 24 | 0.2685 | 0.4219 |
| curved_torus | 7 | 2.82310 | 2.66333 | 1.98272 | 0 / 24 | 0.3289 | 0.5078 |
| ellipsoid_cluster | 1337 | 2.13430 | 1.95017 | 1.72167 | 1 / 24 | 0.3758 | 0.4320 |
| ellipsoid_cluster | 7 | 2.57898 | 2.75930 | 2.08037 | 0 / 24 | 0.3893 | 0.5040 |

The gate pools every view of the held-out mesh. A view index is the same camera direction on every mesh, so the views the recipe's split keeps out of training were never seen in any mesh; that column is the stricter reading, and it decides nothing. Axis accuracy compares with the labeler's own axis.

## Against SAH (reported, not gated)

| held-out mesh | seed | model / SAH | degenerate views |
|:---|---:|---:|---:|
| bunny | 1337 | 1.00000 | 24 / 24 |
| bunny | 7 | 1.00371 | 14 / 24 |
| elongated_diagonal | 1337 | 1.23575 | 23 / 24 |
| elongated_diagonal | 7 | 1.12862 | 24 / 24 |
| high_depth_complexity | 1337 | 1.45417 | 16 / 24 |
| high_depth_complexity | 7 | 1.24796 | 21 / 24 |
| curved_torus | 1337 | 1.06184 | 16 / 24 |
| curved_torus | 7 | 1.01881 | 20 / 24 |
| ellipsoid_cluster | 1337 | 1.01001 | 16 / 24 |
| ellipsoid_cluster | 7 | 1.00000 | 24 / 24 |

**The gate does not compare against SAH**, so a PASS with model / SAH above 1.0 means the model beat the longest-axis heuristic and still cost more than a plain SAH tree. These costs are nosp_pred_eval's: the predicted levels, then SAH below them. The gate's costs are nosp_recursive_eval's, which stops at the predicted levels, so the two columns do not compare with each other. nosp_pred_eval ran as a forensic run, because a held-out mesh is by design not what the model trained on. A degenerate view has a refused split, or none: SAH from that node down.
