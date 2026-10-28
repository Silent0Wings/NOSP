# kNN Cross-Mesh Transfer (idea 31): LOMO summary

> **Gate (declared, rule 4):** Zero-shot kNN transfer: pooled eta >= 0.20 and cost ratio <= 1.05 for every held-out mesh of the 5 LOMO folds  
> **Verdict:** **FAIL** (0/5 held-out meshes satisfy the gate) | **Mode:** `full` | **Views per mesh:** `80` | **Rays:** `32` | **Seed:** `1337`  
> **Parameters:** k_mesh=2, k=5, eps=0.001, few_shot=8,16,32  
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
| `bunny` | 80 | -1.9452 | -3.1233 | -1.2027 | 1.0387 | 1.0253 | 86.2% | FAIL |
| `elongated_diagonal` | 80 | -160.8014 | -138.4874 | -4.5443 | 3.7136 | 3.6523 | 95.0% | FAIL |
| `high_depth_complexity` | 80 | -14.4448 | -44.4495 | -20.5864 | 1.8046 | 1.7153 | 86.2% | FAIL |
| `curved_torus` | 80 | -2.8072 | -13.8577 | -1.4380 | 1.0552 | 1.0401 | 75.0% | FAIL |
| `ellipsoid_cluster` | 80 | -0.7072 | -0.7181 | -0.5832 | 1.0655 | 1.0261 | 77.5% | FAIL |

### 2b. Zero-shot diagnostics

| Held-Out Mesh | mean cost reduction % | rejected fallbacks | own-winner matches |
|:---|---:|---:|---:|
| `bunny` | -2.5260 | 2 | 0 |
| `elongated_diagonal` | -265.2346 | 0 | 0 |
| `high_depth_complexity` | -71.5276 | 0 | 0 |
| `curved_torus` | -4.0129 | 0 | 1 |
| `ellipsoid_cluster` | -2.6138 | 0 | 0 |

### 2c. Few-shot arms (not gated) with their zero-shot pair on the same views

Rejected bins: when the voted bin has a non-finite measured cost on the target, the fold falls back to the SAH cost (eta = 0) and counts it in `rejected_fallbacks` (see 2b). Idea 17 would have propagated the inf instead.

#### few_shot_8

| Held-Out Mesh | Arm | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio | SAH Ratio | Regr % | Status |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|:---:|
| `bunny` | few_shot_8 | 72 | -1.6990 | -2.8897 | -0.8957 | 1.0356 | 1.0221 | 79.2% | not gated |
| `bunny` | zero_shot_same_views | 72 | -1.9295 | -3.1924 | -1.2301 | 1.0387 | 1.0251 | 84.7% | not gated |
| `elongated_diagonal` | few_shot_8 | 72 | -164.3836 | -130.5258 | -2.8171 | 3.3644 | 3.3170 | 95.8% | not gated |
| `elongated_diagonal` | zero_shot_same_views | 72 | -181.7788 | -133.6470 | -4.0105 | 3.6131 | 3.5621 | 97.2% | not gated |
| `high_depth_complexity` | few_shot_8 | 72 | -11.8081 | -35.1626 | -8.3771 | 1.6727 | 1.5893 | 73.6% | not gated |
| `high_depth_complexity` | zero_shot_same_views | 72 | -13.8236 | -38.7184 | -20.0482 | 1.7786 | 1.6898 | 84.7% | not gated |
| `curved_torus` | few_shot_8 | 72 | -2.5070 | -12.7816 | -1.0122 | 1.0517 | 1.0364 | 69.4% | not gated |
| `curved_torus` | zero_shot_same_views | 72 | -2.6512 | -12.8721 | -1.2111 | 1.0538 | 1.0385 | 75.0% | not gated |
| `ellipsoid_cluster` | few_shot_8 | 72 | -0.5620 | -0.5586 | -0.4718 | 1.0604 | 1.0209 | 70.8% | not gated |
| `ellipsoid_cluster` | zero_shot_same_views | 72 | -0.6956 | -0.6958 | -0.5129 | 1.0655 | 1.0259 | 77.8% | not gated |

#### few_shot_16

| Held-Out Mesh | Arm | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio | SAH Ratio | Regr % | Status |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|:---:|
| `bunny` | few_shot_16 | 64 | -1.5883 | -2.8392 | -0.6655 | 1.0350 | 1.0212 | 84.4% | not gated |
| `bunny` | zero_shot_same_views | 64 | -1.8736 | -3.0256 | -0.8381 | 1.0388 | 1.0250 | 85.9% | not gated |
| `elongated_diagonal` | few_shot_16 | 64 | -116.0986 | -109.0522 | -0.6379 | 3.1079 | 3.0530 | 82.8% | not gated |
| `elongated_diagonal` | zero_shot_same_views | 64 | -150.4628 | -138.2379 | -3.7673 | 3.7265 | 3.6606 | 95.3% | not gated |
| `high_depth_complexity` | few_shot_16 | 64 | -10.1288 | -33.1824 | -7.2293 | 1.5811 | 1.5027 | 65.6% | not gated |
| `high_depth_complexity` | zero_shot_same_views | 64 | -13.8752 | -43.7505 | -18.2890 | 1.7768 | 1.6886 | 85.9% | not gated |
| `curved_torus` | few_shot_16 | 64 | -2.1737 | -12.8457 | -0.1481 | 1.0448 | 1.0303 | 62.5% | not gated |
| `curved_torus` | zero_shot_same_views | 64 | -2.8100 | -14.0766 | -1.3172 | 1.0538 | 1.0391 | 75.0% | not gated |
| `ellipsoid_cluster` | few_shot_16 | 64 | -0.4466 | -0.4839 | -0.4911 | 1.0541 | 1.0161 | 64.1% | not gated |
| `ellipsoid_cluster` | zero_shot_same_views | 64 | -0.7268 | -0.7404 | -0.6220 | 1.0646 | 1.0262 | 76.6% | not gated |

#### few_shot_32

| Held-Out Mesh | Arm | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio | SAH Ratio | Regr % | Status |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|:---:|
| `bunny` | few_shot_32 | 48 | -1.3559 | -1.8820 | -0.6280 | 1.0311 | 1.0177 | 79.2% | not gated |
| `bunny` | zero_shot_same_views | 48 | -1.8625 | -3.2714 | -0.7578 | 1.0378 | 1.0243 | 85.4% | not gated |
| `elongated_diagonal` | few_shot_32 | 48 | -103.2973 | -123.3027 | 0.0000 | 2.8801 | 2.8291 | 70.8% | not gated |
| `elongated_diagonal` | zero_shot_same_views | 48 | -153.6598 | -150.9727 | -5.9794 | 3.7880 | 3.7209 | 93.8% | not gated |
| `high_depth_complexity` | few_shot_32 | 48 | -5.9916 | -24.4564 | -0.0007 | 1.3759 | 1.3057 | 50.0% | not gated |
| `high_depth_complexity` | zero_shot_same_views | 48 | -14.1090 | -51.9259 | -20.6929 | 1.8124 | 1.7199 | 85.4% | not gated |
| `curved_torus` | few_shot_32 | 48 | -1.9147 | -16.0101 | 0.0000 | 1.0405 | 1.0262 | 56.2% | not gated |
| `curved_torus` | zero_shot_same_views | 48 | -2.9909 | -17.4756 | -1.7535 | 1.0554 | 1.0410 | 77.1% | not gated |
| `ellipsoid_cluster` | few_shot_32 | 48 | -0.0070 | -0.0204 | 0.3028 | 1.0395 | 1.0003 | 41.7% | not gated |
| `ellipsoid_cluster` | zero_shot_same_views | 48 | -0.7220 | -0.7413 | -0.7555 | 1.0676 | 1.0273 | 83.3% | not gated |

### 2d. Upper reference (self) and baseline (training-majority constant bin)

| Held-Out Mesh | Arm | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio | SAH Ratio | Regr % | Status |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|:---:|
| `bunny` | self | 80 | -0.1294 | -0.6950 | 0.0235 | 1.0149 | 1.0017 | 47.5% | not gated |
| `elongated_diagonal` | self | 80 | -1.9253 | -21.3803 | 0.0246 | 1.0491 | 1.0318 | 26.2% | not gated |
| `high_depth_complexity` | self | 80 | 0.8442 | 0.2734 | 1.0000 | 1.0081 | 0.9582 | 13.8% | not gated |
| `curved_torus` | self | 80 | 0.6268 | 0.0822 | 0.8286 | 1.0054 | 0.9910 | 12.5% | not gated |
| `ellipsoid_cluster` | self | 80 | 0.8350 | 0.8291 | 1.0000 | 1.0063 | 0.9691 | 1.2% | not gated |
| `bunny` | constant (bin 127) | 80 | -2.4836 | -3.9114 | -1.8981 | 1.0458 | 1.0323 | 96.2% | not gated |
| `elongated_diagonal` | constant (bin 84) | 80 | -50.5663 | -84.4125 | -24.5961 | 1.8648 | 1.8341 | 100.0% | not gated |
| `high_depth_complexity` | constant (bin 127) | 80 | -19.8522 | -55.1232 | -34.1642 | 2.0863 | 1.9830 | 100.0% | not gated |
| `curved_torus` | constant (bin 127) | 80 | 0.0034 | -0.4113 | 0.0000 | 1.0145 | 1.0000 | 36.2% | not gated |
| `ellipsoid_cluster` | constant (bin 127) | 80 | -0.0300 | -0.0566 | 0.0769 | 1.0395 | 1.0011 | 42.5% | not gated |

---

## 3. Which meshes each fold borrowed from

`silhouette_cosine` is the occupancy-similarity proxy (plan section 7): the cosine between target and pool silhouette signatures. Transfer is expected to be weakest where it is low.

| Held-Out Mesh | Pool | selected_meshes | mesh_distances | mesh_weights | borrowed_from | silhouette_cosine |
|:---|:---|:---|:---|:---|:---|---:|
| `bunny` | elongated_diagonal, high_depth_complexity, curved_torus, ellipsoid_cluster | ["ellipsoid_cluster", "curved_torus"] | {"curved_torus": 14.7989814, "ellipsoid_cluster": 13.5564939, "elongated_diagonal": 16.0692752, "high_depth_complexity": 18.0978885} | {"curved_torus": 0.0675676524, "ellipsoid_cluster": 0.0737599446} | {"curved_torus": 191, "ellipsoid_cluster": 209, "elongated_diagonal": 0, "high_depth_complexity": 0} | {"curved_torus": 0.992887185, "ellipsoid_cluster": 0.993614461, "elongated_diagonal": 0.986119335, "high_depth_complexity": 0.99764987} |
| `elongated_diagonal` | bunny, high_depth_complexity, curved_torus, ellipsoid_cluster | ["ellipsoid_cluster", "curved_torus"] | {"bunny": 9.39251366, "curved_torus": 9.29144704, "ellipsoid_cluster": 7.83740297, "high_depth_complexity": 17.0960129} | {"curved_torus": 0.10761428, "ellipsoid_cluster": 0.127577008} | {"bunny": 0, "curved_torus": 186, "ellipsoid_cluster": 214, "high_depth_complexity": 0} | {"bunny": 0.986119335, "curved_torus": 0.997942236, "ellipsoid_cluster": 0.996481107, "high_depth_complexity": 0.992585242} |
| `high_depth_complexity` | bunny, elongated_diagonal, curved_torus, ellipsoid_cluster | ["bunny", "curved_torus"] | {"bunny": 16.4036549, "curved_torus": 16.9561297, "ellipsoid_cluster": 17.0614111, "elongated_diagonal": 26.0599446} | {"bunny": 0.0609583078, "curved_torus": 0.0589722445} | {"bunny": 210, "curved_torus": 190, "ellipsoid_cluster": 0, "elongated_diagonal": 0} | {"bunny": 0.99764987, "curved_torus": 0.996876012, "ellipsoid_cluster": 0.996326878, "elongated_diagonal": 0.992585242} |
| `curved_torus` | bunny, elongated_diagonal, high_depth_complexity, ellipsoid_cluster | ["ellipsoid_cluster", "bunny"] | {"bunny": 4.22092972, "ellipsoid_cluster": 3.0537317, "elongated_diagonal": 6.00644873, "high_depth_complexity": 8.08933819} | {"bunny": 0.236858514, "ellipsoid_cluster": 0.327360992} | {"bunny": 183, "ellipsoid_cluster": 217, "elongated_diagonal": 0, "high_depth_complexity": 0} | {"bunny": 0.992887185, "ellipsoid_cluster": 0.999160949, "elongated_diagonal": 0.997942236, "high_depth_complexity": 0.996876012} |
| `ellipsoid_cluster` | bunny, elongated_diagonal, high_depth_complexity, curved_torus | ["bunny", "curved_torus"] | {"bunny": 5.29169036, "curved_torus": 6.7331285, "elongated_diagonal": 8.18257438, "high_depth_complexity": 10.2112534} | {"bunny": 0.188939827, "curved_torus": 0.148497315} | {"bunny": 216, "curved_torus": 184, "elongated_diagonal": 0, "high_depth_complexity": 0} | {"bunny": 0.993614461, "curved_torus": 0.999160949, "elongated_diagonal": 0.996481107, "high_depth_complexity": 0.996326878} |

---

## 4. Comparison with idea 17 (cited, not rerun)

Source: `playground/17_cross_mesh_generalization/reports/verdict.json` key_metrics. Idea 17 is a ResMLP trained on the other four meshes; idea 31 is zero-shot kNN lookup. Both use the same LOMO folds and datasets.

**Gate difference (not the same gate):** idea 17 decides one run-level row (mean LOMO mean eta >= 0.20). Idea 31 decides per held-out mesh: pooled eta >= 0.20 AND cost ratio <= 1.05 on every fold (plan Stage 0 Item 1). The numbers below are comparable; the verdicts are not.

| Quantity | Idea 17 (ResMLP, LOMO) | Idea 31 zero-shot kNN (mean over folds) |
|:---|---:|---:|
| mean eta | -13.7643 | -40.1272 |
| eta (pooled) | -4.0758 | -36.1411 |
| cost ratio | 1.1916 | 1.7355 |
| SAH ratio | 1.1571 | 1.6918 |
| regression % | 81.7500 | 84.0000 |

---

## 5. Dragon tessellation sanity (not gated)

Target `dragon_res1`, pool `dragon_res2`, `dragon_res3`, `dragon_res4`, k_mesh=2. Same-shape tessellations are near-duplicates, so this is a sanity check of the transfer path only, never a LOMO fold.

| Arm | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio | SAH Ratio | Regr % | Status |
|:---|---:|---:|---:|---:|---:|---:|---:|:---:|
| zero_shot | 80 | 0.2480 | -0.1936 | 0.3266 | 1.0165 | 0.9947 | 30.0% | not gated |
| self | 80 | 0.1123 | -0.5619 | 0.0572 | 1.0194 | 0.9976 | 36.2% | not gated |

---

**Conclusion:** gate verdict FAIL: every held-out mesh must satisfy eta_pooled >= 0.2 and cost_ratio <= 1.05: 0/5 pass. Zero-shot per-fold pooled eta: bunny -1.9452, elongated_diagonal -160.8014, high_depth_complexity -14.4448, curved_torus -2.8072, ellipsoid_cluster -0.7072; cost ratio: bunny 1.0387, elongated_diagonal 3.7136, high_depth_complexity 1.8046, curved_torus 1.0552, ellipsoid_cluster 1.0655. Dragon sanity (not gated): dragon_res1 zero-shot eta_pooled 0.2480, self 0.1123.
