# 49_mesh_embedding_conditioning - gate summary (full run)

meshes: ['bunny', 'elongated_diagonal', 'high_depth_complexity', 'curved_torus', 'ellipsoid_cluster']  
seeds: [1337, 7, 42]  
views per mesh: 240, rays: 64, predicted levels: 2, epochs: 60  
training views per training mesh: 180; never trained on any mesh: 60  
gate: for every held-out mesh: pooled conditioned-model cost / pooled depth-2 heuristic cost < 1.0, and pooled over all folds conditioned-model cost / no-descriptor cost <= 0.99  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/5 held-out mesh units pass**

## The gate (scorer: nosp_recursive_eval, both arms and the heuristic)

| held-out mesh | conditioned / heuristic (GATE) | conditioned / no-descriptor, all folds (GATE) | unit | conditioned / no-descriptor, this mesh | this mesh's share of the no-descriptor all-folds cost |
|:---|---:|---:|:---|---:|---:|
| bunny | 1.42253 | 1.23623 | fail | 1.32280 | 0.709 |
| elongated_diagonal | 2.45391 | 1.23623 | fail | 0.44377 | 0.057 |
| high_depth_complexity | 0.82315 | 1.23623 | fail | 0.82588 | 0.042 |
| curved_torus | 2.23932 | 1.23623 | fail | 1.51869 | 0.102 |
| ellipsoid_cluster | 1.10261 | 1.23623 | fail | 0.92777 | 0.091 |

A mesh's ratio pools its views and seeds. The all-folds ratio sums raw costs, so a mesh with a larger cost counts for more; the last column shows how much. It is one number, so if it misses its threshold every unit fails.

## Per seed, and the noise to read a gain against (scorer: nosp_recursive_eval; reported, not gated)

The conditioned arm cost no less than the no-descriptor arm over all folds (gain -0.23623). All-folds ratio per seed: seed 1337 1.20392, seed 7 1.35666, seed 42 1.12397; better on 0 of 3 seeds. Mesh x seed units below the heuristic: no-descriptor 3 / 15, conditioned 3 / 15.

| held-out mesh | no-descriptor / heuristic, seed range | conditioned / heuristic, seed range | mean improvement | improvement inside the no-descriptor range's width? |
|:---|---:|---:|---:|:---|
| bunny | 0.9681 - 1.2502 | 1.1790 - 1.8553 | -0.3471 | no |
| elongated_diagonal | 5.2921 - 5.6514 | 1.7654 - 3.7479 | +3.0757 | no |
| high_depth_complexity | 0.8952 - 1.1532 | 0.7891 - 0.8793 | +0.1735 | yes |
| curved_torus | 1.4115 - 1.5878 | 2.2191 - 2.2543 | -0.7648 | no |
| ellipsoid_cluster | 1.1342 - 1.2221 | 1.0863 - 1.1327 | +0.0858 | yes |

| held-out mesh | seed | no-descriptor / heuristic | conditioned / heuristic | conditioned / no-descriptor | same, never-seen directions only | views better than no-descriptor | axis accuracy, no-descriptor | axis accuracy, conditioned |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | 1337 | 0.96809 | 1.23334 | 1.27400 | 1.28976 | 62 / 240 | 0.4369 | 0.3196 |
| bunny | 7 | 1.25017 | 1.85526 | 1.48400 | 1.50645 | 0 / 240 | 0.2655 | 0.1851 |
| bunny | 42 | 1.00792 | 1.17900 | 1.16973 | 1.15918 | 74 / 240 | 0.4161 | 0.3506 |
| elongated_diagonal | 1337 | 5.29212 | 1.84841 | 0.34928 | 0.28887 | 205 / 240 | 0.2200 | 0.3611 |
| elongated_diagonal | 7 | 5.64545 | 3.74789 | 0.66388 | 0.67100 | 100 / 240 | 0.2226 | 0.3050 |
| elongated_diagonal | 42 | 5.65138 | 1.76545 | 0.31239 | 0.31234 | 211 / 240 | 0.2022 | 0.3628 |
| high_depth_complexity | 1337 | 0.94170 | 0.78910 | 0.83795 | 0.83695 | 147 / 240 | 0.7039 | 0.9098 |
| high_depth_complexity | 7 | 1.15317 | 0.87926 | 0.76247 | 0.79028 | 202 / 240 | 0.5273 | 0.7103 |
| high_depth_complexity | 42 | 0.89521 | 0.80110 | 0.89488 | 0.90655 | 149 / 240 | 0.7611 | 0.9034 |
| curved_torus | 1337 | 1.42421 | 2.25434 | 1.58287 | 1.56725 | 26 / 240 | 0.4030 | 0.4127 |
| curved_torus | 7 | 1.58781 | 2.24452 | 1.41360 | 1.45864 | 42 / 240 | 0.4321 | 0.4159 |
| curved_torus | 42 | 1.41152 | 2.21910 | 1.57214 | 1.58548 | 15 / 240 | 0.4166 | 0.4114 |
| ellipsoid_cluster | 1337 | 1.13418 | 1.08882 | 0.96001 | 0.93212 | 136 / 240 | 0.4725 | 0.2903 |
| ellipsoid_cluster | 7 | 1.20904 | 1.08626 | 0.89844 | 0.89345 | 152 / 240 | 0.4731 | 0.2936 |
| ellipsoid_cluster | 42 | 1.22213 | 1.13275 | 0.92686 | 0.89705 | 139 / 240 | 0.4934 | 0.2988 |

A view index is the same camera direction on every mesh, so the views the recipe's split keeps out of training were never seen in any mesh. Axis accuracy is on the held-out mesh, against the labeler's axis.

## Against SAH (scorer: nosp_pred_eval; reported, not gated)

| held-out mesh | seed | no-descriptor / SAH | conditioned / SAH | degenerate views, no-descriptor / conditioned |
|:---|---:|---:|---:|---:|
| bunny | 1337 | 1.02473 | 1.06952 | 0 / 0 of 240 |
| bunny | 7 | 1.04974 | 1.12416 | 0 / 17 of 240 |
| bunny | 42 | 1.03753 | 1.05214 | 0 / 0 of 240 |
| elongated_diagonal | 1337 | 1.46861 | 1.22321 | 216 / 37 of 240 |
| elongated_diagonal | 7 | 1.46372 | 1.35028 | 240 / 141 of 240 |
| elongated_diagonal | 42 | 1.50943 | 1.19842 | 240 / 33 of 240 |
| high_depth_complexity | 1337 | 1.59514 | 1.26111 | 10 / 2 of 240 |
| high_depth_complexity | 7 | 1.84017 | 1.54484 | 39 / 0 of 240 |
| high_depth_complexity | 42 | 1.59231 | 1.34042 | 0 / 0 of 240 |
| curved_torus | 1337 | 1.07387 | 1.26735 | 0 / 0 of 240 |
| curved_torus | 7 | 1.11511 | 1.22537 | 0 / 0 of 240 |
| curved_torus | 42 | 1.06371 | 1.22097 | 0 / 0 of 240 |
| ellipsoid_cluster | 1337 | 1.02583 | 1.06086 | 0 / 0 of 240 |
| ellipsoid_cluster | 7 | 1.02531 | 1.05470 | 0 / 0 of 240 |
| ellipsoid_cluster | 42 | 1.03218 | 1.05413 | 0 / 0 of 240 |

**The gate does not compare against SAH**, so a PASS with these above 1.0 means the arm beat the longest-axis heuristic and still cost more than a plain SAH tree. These costs are the predicted levels, then SAH below them. The gate's costs stop at the predicted levels, so these columns do not compare with the ones above. nosp_pred_eval ran as a forensic run, because a held-out mesh is by design not what the model trained on. A degenerate view has a refused split, or none: SAH from that node down.

## How far each held-out mesh sits from its training meshes

| held-out mesh | largest abs z of its descriptor | feature |
|:---|---:|:---|
| bunny | 14.20 | density_factor |
| elongated_diagonal | 4.46 | pca_lambda_1 |
| high_depth_complexity | 3.80 | pca_lambda_3 |
| curved_torus | 1.91 | pca_lambda_2 |
| ellipsoid_cluster | 5.98 | aspect_ratio_z |

Four training meshes give the model four descriptor values to learn from, and a large z is an extrapolation beyond all of them. No z is clipped.
