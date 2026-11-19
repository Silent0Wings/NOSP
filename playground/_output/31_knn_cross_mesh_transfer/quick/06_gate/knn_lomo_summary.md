# kNN Cross-Mesh Transfer (idea 31): LOMO summary

> **Gate (declared, rule 4):** Zero-shot kNN transfer: pooled eta >= 0.20 and cost ratio <= 1.05 for every held-out mesh of the 5 LOMO folds  
> **Verdict:** **FAIL** (0/5 held-out meshes satisfy the gate) | **Mode:** `quick` | **Views per mesh:** `20` | **Rays:** `16` | **Seed:** `1337`  
> **Parameters:** k_mesh=2, k=5, eps=0.001, few_shot=8,16  
> **Detail:** every held-out mesh must satisfy eta_pooled >= 0.2 and cost_ratio <= 1.05: 0/5 pass

---

## 1. Descriptors and distances

Dims 0..7 of the tool descriptor were checked against `geometry_descriptors.extract_mesh_descriptors` within abs 1e-05 (passed). The 24D vector is the idea-17 8D descriptor plus a 16-bin sorted silhouette signature.

### 1a. Idea-17 8D descriptor (tool output)

| Mesh | aspect_ratio_y | aspect_ratio_z | compactness | pca_lambda_1 | pca_lambda_2 | pca_lambda_3 | log_triangles | density_factor |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| `bunny` | 0.9905 | 0.7759 | 0.3536 | 0.5589 | 0.2700 | 0.1711 | 0.7393 | 1.1524 |
| `elongated_diagonal` | 0.1048 | 1.0000 | 0.0702 | 0.9651 | 0.0174 | 0.0174 | 0.4833 | 0.5670 |
| `high_depth_complexity` | 1.5200 | 1.0000 | 0.3244 | 0.3508 | 0.3508 | 0.2983 | 0.4571 | 0.4956 |
| `curved_torus` | 0.2500 | 1.0000 | 0.1612 | 0.4750 | 0.4750 | 0.0500 | 0.5772 | 0.5631 |
| `ellipsoid_cluster` | 0.5091 | 0.3636 | 0.2154 | 0.6285 | 0.2884 | 0.0831 | 0.5716 | 0.6127 |

### 1b. Silhouette signature (dims 8..23)

| Mesh | min | max | mean |
|:---|---:|---:|---:|
| `bunny` | 0.1765 | 0.2483 | 0.2108 |
| `elongated_diagonal` | 0.0298 | 0.0962 | 0.0725 |
| `high_depth_complexity` | 0.3223 | 0.5264 | 0.4424 |
| `curved_torus` | 0.1284 | 0.2734 | 0.2092 |
| `ellipsoid_cluster` | 0.1367 | 0.2754 | 0.2062 |

### 1c. Pairwise distance (24D, z-scored over the 5 LOMO meshes, Euclidean)

| | `bunny` | `elongated_diagonal` | `high_depth_complexity` | `curved_torus` | `ellipsoid_cluster` |
|:---|---:|---:|---:|---:|---:|
| `bunny` | 0.000 | 7.438 | 8.910 | 4.404 | 3.876 |
| `elongated_diagonal` | 7.438 | 0.000 | 13.685 | 6.121 | 6.022 |
| `high_depth_complexity` | 8.910 | 13.685 | 0.000 | 8.846 | 9.062 |
| `curved_torus` | 4.404 | 6.121 | 8.846 | 0.000 | 3.077 |
| `ellipsoid_cluster` | 3.876 | 6.022 | 9.062 | 3.077 | 0.000 |

---

## 2. Per-fold results

Each fold: target = held-out mesh, pool = the other four LOMO meshes. Zero-shot uses no labels of the target. Few-shot arms add m measured views of the target to the index; their ids are in the tool's `shot_view_ids`.

### 2a. Zero-shot (gated)

| Held-Out Mesh | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio (C_pred/C_opt) | SAH Ratio (C_pred/C_SAH) | Regr % | Status |
|:---|---:|---:|---:|---:|---:|---:|---:|:---:|
| `bunny` | 20 | -0.7230 | -3.4004 | -0.4400 | 1.0611 | 1.0248 | 65.0% | FAIL |
| `elongated_diagonal` | 20 | -76.0095 | -154.1674 | -43.7048 | 3.5464 | 3.4329 | 95.0% | FAIL |
| `high_depth_complexity` | 20 | -9.0865 | -10.3762 | -2.3817 | 1.5690 | 1.4852 | 80.0% | FAIL |
| `curved_torus` | 20 | -1.7701 | -3.0915 | -1.0727 | 1.0684 | 1.0427 | 80.0% | FAIL |
| `ellipsoid_cluster` | 20 | -0.4924 | -0.8118 | -0.4680 | 1.0782 | 1.0245 | 65.0% | FAIL |

### 2b. Zero-shot diagnostics

| Held-Out Mesh | mean cost reduction % | rejected fallbacks | own-winner matches |
|:---|---:|---:|---:|
| `bunny` | -2.4769 | 1 | 0 |
| `elongated_diagonal` | -243.2855 | 0 | 0 |
| `high_depth_complexity` | -48.5219 | 0 | 0 |
| `curved_torus` | -4.2658 | 0 | 1 |
| `ellipsoid_cluster` | -2.4508 | 0 | 0 |

### 2c. Few-shot arms (not gated) with their zero-shot pair on the same views

Rejected bins: when the voted bin has a non-finite measured cost on the target, the fold falls back to the SAH cost (eta = 0) and counts it in `rejected_fallbacks` (see 2b). Idea 17 would have propagated the inf instead.

#### few_shot_8

| Held-Out Mesh | Arm | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio | SAH Ratio | Regr % | Status |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|:---:|
| `bunny` | few_shot_8 | 12 | -0.4023 | -1.2689 | -0.1308 | 1.0473 | 1.0131 | 50.0% | not gated |
| `bunny` | zero_shot_same_views | 12 | -0.6236 | -1.4557 | -0.3994 | 1.0547 | 1.0203 | 66.7% | not gated |
| `elongated_diagonal` | few_shot_8 | 12 | -55.9188 | -170.2926 | -1.5812 | 2.3230 | 2.2702 | 75.0% | not gated |
| `elongated_diagonal` | zero_shot_same_views | 12 | -128.9526 | -229.0300 | -75.0214 | 4.0205 | 3.9292 | 100.0% | not gated |
| `high_depth_complexity` | few_shot_8 | 12 | -3.8877 | -2.8478 | -0.1442 | 1.3250 | 1.2424 | 58.3% | not gated |
| `high_depth_complexity` | zero_shot_same_views | 12 | -8.6484 | -8.6333 | -3.4112 | 1.6416 | 1.5393 | 91.7% | not gated |
| `curved_torus` | few_shot_8 | 12 | -1.1408 | -3.7264 | -0.6340 | 1.0402 | 1.0210 | 83.3% | not gated |
| `curved_torus` | zero_shot_same_views | 12 | -3.0548 | -4.7787 | -2.4626 | 1.0761 | 1.0563 | 91.7% | not gated |
| `ellipsoid_cluster` | few_shot_8 | 12 | 0.3481 | 0.0371 | 0.3202 | 1.0344 | 0.9826 | 25.0% | not gated |
| `ellipsoid_cluster` | zero_shot_same_views | 12 | -0.2788 | -0.5126 | -0.3401 | 1.0674 | 1.0140 | 66.7% | not gated |

#### few_shot_16

| Held-Out Mesh | Arm | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio | SAH Ratio | Regr % | Status |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|:---:|
| `bunny` | few_shot_16 | 4 | -0.6331 | -1.6889 | -0.6673 | 1.0621 | 1.0232 | 50.0% | not gated |
| `bunny` | zero_shot_same_views | 4 | -0.4266 | -1.4234 | -0.1756 | 1.0542 | 1.0156 | 50.0% | not gated |
| `elongated_diagonal` | few_shot_16 | 4 | 0.0773 | 0.0651 | -0.0421 | 1.0531 | 0.9958 | 50.0% | not gated |
| `elongated_diagonal` | zero_shot_same_views | 4 | -44.4743 | -48.6473 | -30.6841 | 3.6155 | 3.4189 | 100.0% | not gated |
| `high_depth_complexity` | few_shot_16 | 4 | 0.2883 | -0.2846 | -0.4025 | 1.0410 | 0.9843 | 75.0% | not gated |
| `high_depth_complexity` | zero_shot_same_views | 4 | -8.9860 | -15.9347 | -11.8274 | 1.5759 | 1.4899 | 75.0% | not gated |
| `curved_torus` | few_shot_16 | 4 | -0.8228 | -0.3596 | -0.1869 | 1.0456 | 1.0201 | 100.0% | not gated |
| `curved_torus` | zero_shot_same_views | 4 | -2.1422 | -0.2174 | -0.2419 | 1.0786 | 1.0523 | 75.0% | not gated |
| `ellipsoid_cluster` | few_shot_16 | 4 | 0.5167 | 0.6369 | 0.8591 | 1.0254 | 0.9742 | 25.0% | not gated |
| `ellipsoid_cluster` | zero_shot_same_views | 4 | -0.2260 | -0.6811 | -0.1764 | 1.0644 | 1.0113 | 50.0% | not gated |

### 2d. Upper reference (self) and baseline (training-majority constant bin)

| Held-Out Mesh | Arm | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio | SAH Ratio | Regr % | Status |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|:---:|
| `bunny` | self | 20 | -0.5597 | -3.3307 | -0.9641 | 1.0553 | 1.0192 | 60.0% | not gated |
| `elongated_diagonal` | self | 20 | -0.4029 | -2.3697 | -0.1120 | 1.0464 | 1.0129 | 60.0% | not gated |
| `high_depth_complexity` | self | 20 | 0.2218 | -0.1320 | 0.0034 | 1.0439 | 0.9882 | 50.0% | not gated |
| `curved_torus` | self | 20 | -0.3594 | -1.2009 | -0.4325 | 1.0336 | 1.0087 | 65.0% | not gated |
| `ellipsoid_cluster` | self | 20 | 0.3306 | 0.1106 | 0.5319 | 1.0351 | 0.9835 | 20.0% | not gated |
| `bunny` | constant (bin 80) | 20 | -0.7379 | -4.8040 | -0.7938 | 1.0616 | 1.0253 | 65.0% | not gated |
| `elongated_diagonal` | constant (bin 80) | 20 | -25.1906 | -47.4951 | -22.0276 | 1.8660 | 1.8063 | 100.0% | not gated |
| `high_depth_complexity` | constant (bin 80) | 20 | -0.1241 | -0.1624 | 0.0760 | 1.0634 | 1.0066 | 40.0% | not gated |
| `curved_torus` | constant (bin 80) | 20 | -3.3388 | -10.0829 | -3.0027 | 1.1071 | 1.0805 | 100.0% | not gated |
| `ellipsoid_cluster` | constant (bin 98) | 20 | -1.1559 | -1.6159 | -1.0979 | 1.1129 | 1.0575 | 95.0% | not gated |

---

## 3. Which meshes each fold borrowed from

`silhouette_cosine` is the occupancy-similarity proxy (plan section 7): the cosine between target and pool silhouette signatures. Transfer is expected to be weakest where it is low.

| Held-Out Mesh | Pool | selected_meshes | mesh_distances | mesh_weights | borrowed_from | silhouette_cosine |
|:---|:---|:---|:---|:---|:---|---:|
| `bunny` | elongated_diagonal, high_depth_complexity, curved_torus, ellipsoid_cluster | ["ellipsoid_cluster", "curved_torus"] | {"curved_torus": 14.7989814, "ellipsoid_cluster": 13.5564939, "elongated_diagonal": 16.0692752, "high_depth_complexity": 18.0978885} | {"curved_torus": 0.0675676524, "ellipsoid_cluster": 0.0737599446} | {"curved_torus": 45, "ellipsoid_cluster": 55, "elongated_diagonal": 0, "high_depth_complexity": 0} | {"curved_torus": 0.992887185, "ellipsoid_cluster": 0.993614461, "elongated_diagonal": 0.986119335, "high_depth_complexity": 0.99764987} |
| `elongated_diagonal` | bunny, high_depth_complexity, curved_torus, ellipsoid_cluster | ["ellipsoid_cluster", "curved_torus"] | {"bunny": 9.39251366, "curved_torus": 9.29144704, "ellipsoid_cluster": 7.83740297, "high_depth_complexity": 17.0960129} | {"curved_torus": 0.10761428, "ellipsoid_cluster": 0.127577008} | {"bunny": 0, "curved_torus": 46, "ellipsoid_cluster": 54, "high_depth_complexity": 0} | {"bunny": 0.986119335, "curved_torus": 0.997942236, "ellipsoid_cluster": 0.996481107, "high_depth_complexity": 0.992585242} |
| `high_depth_complexity` | bunny, elongated_diagonal, curved_torus, ellipsoid_cluster | ["bunny", "curved_torus"] | {"bunny": 16.4036549, "curved_torus": 16.9561297, "ellipsoid_cluster": 17.0614111, "elongated_diagonal": 26.0599446} | {"bunny": 0.0609583078, "curved_torus": 0.0589722445} | {"bunny": 57, "curved_torus": 43, "ellipsoid_cluster": 0, "elongated_diagonal": 0} | {"bunny": 0.99764987, "curved_torus": 0.996876012, "ellipsoid_cluster": 0.996326878, "elongated_diagonal": 0.992585242} |
| `curved_torus` | bunny, elongated_diagonal, high_depth_complexity, ellipsoid_cluster | ["ellipsoid_cluster", "bunny"] | {"bunny": 4.22092972, "ellipsoid_cluster": 3.0537317, "elongated_diagonal": 6.00644873, "high_depth_complexity": 8.08933819} | {"bunny": 0.236858514, "ellipsoid_cluster": 0.327360992} | {"bunny": 41, "ellipsoid_cluster": 59, "elongated_diagonal": 0, "high_depth_complexity": 0} | {"bunny": 0.992887185, "ellipsoid_cluster": 0.999160949, "elongated_diagonal": 0.997942236, "high_depth_complexity": 0.996876012} |
| `ellipsoid_cluster` | bunny, elongated_diagonal, high_depth_complexity, curved_torus | ["bunny", "curved_torus"] | {"bunny": 5.29169036, "curved_torus": 6.7331285, "elongated_diagonal": 8.18257438, "high_depth_complexity": 10.2112534} | {"bunny": 0.188939827, "curved_torus": 0.148497315} | {"bunny": 55, "curved_torus": 45, "elongated_diagonal": 0, "high_depth_complexity": 0} | {"bunny": 0.993614461, "curved_torus": 0.999160949, "elongated_diagonal": 0.996481107, "high_depth_complexity": 0.996326878} |

---

## 4. Comparison with idea 17 (cited, not rerun)

Source: `playground/17_cross_mesh_generalization/reports/verdict.json` key_metrics. Idea 17 is a ResMLP trained on the other four meshes; idea 31 is zero-shot kNN lookup. Both use the same LOMO folds and datasets.

**Gate difference (not the same gate):** idea 17 decides one run-level row (mean LOMO mean eta >= 0.20). Idea 31 decides per held-out mesh: pooled eta >= 0.20 AND cost ratio <= 1.05 on every fold (plan Stage 0 Item 1). The numbers below are comparable; the verdicts are not.

| Quantity | Idea 17 (ResMLP, LOMO) | Idea 31 zero-shot kNN (mean over folds) |
|:---|---:|---:|
| mean eta | -13.7643 | -34.3695 |
| eta (pooled) | -4.0758 | -17.6163 |
| cost ratio | 1.1916 | 1.6646 |
| SAH ratio | 1.1571 | 1.6020 |
| regression % | 81.7500 | 77.0000 |

---

## 5. Dragon tessellation sanity (not gated)

Target `dragon_res3`, pool `dragon_res4`, k_mesh=1. Same-shape tessellations are near-duplicates, so this is a sanity check of the transfer path only, never a LOMO fold.

| Arm | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio | SAH Ratio | Regr % | Status |
|:---|---:|---:|---:|---:|---:|---:|---:|:---:|
| zero_shot | 20 | -0.0093 | -7.5074 | 0.0457 | 1.0493 | 1.0004 | 40.0% | not gated |
| self | 20 | 0.1231 | -5.6600 | 0.0527 | 1.0429 | 0.9943 | 45.0% | not gated |

---

**Conclusion:** gate verdict FAIL: every held-out mesh must satisfy eta_pooled >= 0.2 and cost_ratio <= 1.05: 0/5 pass. Zero-shot per-fold pooled eta: bunny -0.7230, elongated_diagonal -76.0095, high_depth_complexity -9.0865, curved_torus -1.7701, ellipsoid_cluster -0.4924; cost ratio: bunny 1.0611, elongated_diagonal 3.5464, high_depth_complexity 1.5690, curved_torus 1.0684, ellipsoid_cluster 1.0782. Dragon sanity (not gated): dragon_res3 zero-shot eta_pooled -0.0093, self 0.1231.
