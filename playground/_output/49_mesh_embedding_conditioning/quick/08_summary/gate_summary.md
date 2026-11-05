# 49_mesh_embedding_conditioning - gate summary (quick run)

meshes: ['bunny', 'elongated_diagonal', 'high_depth_complexity', 'curved_torus', 'ellipsoid_cluster']  
seeds: [1337, 7]  
views per mesh: 24, rays: 16, predicted levels: 2, epochs: 4  
training views per training mesh: 18; never trained on any mesh: 6  
gate: for every held-out mesh: pooled conditioned-model cost / pooled depth-2 heuristic cost < 1.0, and pooled over all folds conditioned-model cost / no-descriptor cost <= 0.99  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/5 held-out mesh units pass**

## The gate (scorer: nosp_recursive_eval, both arms and the heuristic)

| held-out mesh | conditioned / heuristic (GATE) | conditioned / no-descriptor, all folds (GATE) | unit | conditioned / no-descriptor, this mesh | this mesh's share of the no-descriptor all-folds cost |
|:---|---:|---:|:---|---:|---:|
| bunny | 2.44759 | 1.00372 | fail | 1.00635 | 0.764 |
| elongated_diagonal | 5.70934 | 1.00372 | fail | 0.99579 | 0.028 |
| high_depth_complexity | 1.49260 | 1.00372 | fail | 0.97860 | 0.030 |
| curved_torus | 2.77749 | 1.00372 | fail | 1.00134 | 0.091 |
| ellipsoid_cluster | 2.34354 | 1.00372 | fail | 0.99444 | 0.087 |

A mesh's ratio pools its views and seeds. The all-folds ratio sums raw costs, so a mesh with a larger cost counts for more; the last column shows how much. It is one number, so if it misses its threshold every unit fails.

## Per seed, and the noise to read a gain against (scorer: nosp_recursive_eval; reported, not gated)

The conditioned arm cost no less than the no-descriptor arm over all folds (gain -0.00372). All-folds ratio per seed: seed 1337 0.98714, seed 7 1.02304; better on 1 of 2 seeds. Mesh x seed units below the heuristic: no-descriptor 0 / 10, conditioned 0 / 10.

| held-out mesh | no-descriptor / heuristic, seed range | conditioned / heuristic, seed range | mean improvement | improvement inside the no-descriptor range's width? |
|:---|---:|---:|---:|:---|
| bunny | 2.1532 - 2.7111 | 2.2210 - 2.6742 | -0.0154 | yes |
| elongated_diagonal | 5.7296 - 5.7374 | 5.6891 - 5.7296 | +0.0241 | no |
| high_depth_complexity | 1.4420 - 1.6084 | 1.3774 - 1.6078 | +0.0326 | yes |
| curved_torus | 2.7244 - 2.8231 | 2.7319 - 2.8231 | -0.0037 | yes |
| ellipsoid_cluster | 2.1343 - 2.5790 | 2.1081 - 2.5790 | +0.0131 | yes |

| held-out mesh | seed | no-descriptor / heuristic | conditioned / heuristic | conditioned / no-descriptor | same, never-seen directions only | views better than no-descriptor | axis accuracy, no-descriptor | axis accuracy, conditioned |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | 1337 | 2.71108 | 2.67417 | 0.98638 | 1.00000 | 1 / 24 | 0.3929 | 0.4226 |
| bunny | 7 | 2.15322 | 2.22100 | 1.03148 | 1.09772 | 4 / 24 | 0.4107 | 0.3988 |
| elongated_diagonal | 1337 | 5.73737 | 5.68910 | 0.99159 | 1.00000 | 1 / 24 | 0.1565 | 0.1565 |
| elongated_diagonal | 7 | 5.72958 | 5.72958 | 1.00000 | 1.00000 | 0 / 24 | 0.1391 | 0.1391 |
| high_depth_complexity | 1337 | 1.44204 | 1.37736 | 0.95515 | 0.91582 | 3 / 24 | 0.1266 | 0.2532 |
| high_depth_complexity | 7 | 1.60844 | 1.60784 | 0.99962 | 0.99852 | 1 / 24 | 0.0000 | 0.0000 |
| curved_torus | 1337 | 2.72443 | 2.73187 | 1.00273 | 1.01332 | 0 / 24 | 0.2685 | 0.2752 |
| curved_torus | 7 | 2.82310 | 2.82310 | 1.00000 | 1.00000 | 0 / 24 | 0.3289 | 0.3356 |
| ellipsoid_cluster | 1337 | 2.13430 | 2.10810 | 0.98772 | 0.98239 | 5 / 24 | 0.3758 | 0.3960 |
| ellipsoid_cluster | 7 | 2.57898 | 2.57898 | 1.00000 | 1.00000 | 0 / 24 | 0.3893 | 0.3960 |

A view index is the same camera direction on every mesh, so the views the recipe's split keeps out of training were never seen in any mesh. Axis accuracy is on the held-out mesh, against the labeler's axis.

## Against SAH (scorer: nosp_pred_eval; reported, not gated)

| held-out mesh | seed | no-descriptor / SAH | conditioned / SAH | degenerate views, no-descriptor / conditioned |
|:---|---:|---:|---:|---:|
| bunny | 1337 | 1.00000 | 0.99914 | 24 / 23 of 24 |
| bunny | 7 | 1.00371 | 1.00532 | 14 / 15 of 24 |
| elongated_diagonal | 1337 | 1.23575 | 1.27253 | 23 / 22 of 24 |
| elongated_diagonal | 7 | 1.12862 | 1.12862 | 24 / 24 of 24 |
| high_depth_complexity | 1337 | 1.45417 | 1.41714 | 16 / 14 of 24 |
| high_depth_complexity | 7 | 1.24796 | 1.24200 | 21 / 22 of 24 |
| curved_torus | 1337 | 1.06184 | 1.06204 | 16 / 16 of 24 |
| curved_torus | 7 | 1.01881 | 1.01881 | 20 / 20 of 24 |
| ellipsoid_cluster | 1337 | 1.01001 | 1.01155 | 16 / 15 of 24 |
| ellipsoid_cluster | 7 | 1.00000 | 1.00000 | 24 / 24 of 24 |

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
