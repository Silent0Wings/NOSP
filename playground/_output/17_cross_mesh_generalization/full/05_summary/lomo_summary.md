# Leave-One-Mesh-Out (LOMO) Cross-Mesh Generalization Summary

> **Gate:** Mean LOMO eta >= 0.20 and Mean Cost Ratio <= 1.05  
> **Verdict:** **FAIL** (Passed folds: 0/5)  
> **Mode:** `full` | **Views per mesh:** `80` | **Epochs:** `20`  

---

## 1. Mesh Suite & Geometric Descriptors (8D)

| Mesh | Aspect Y | Aspect Z | Compactness | PCA lambda 1 | PCA lambda 2 | PCA lambda 3 | Log Tri | Density |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| `bunny` | 0.9905 | 0.7759 | 0.3536 | 0.5589 | 0.2700 | 0.1711 | 0.7393 | 1.1524 |
| `elongated_diagonal` | 0.1048 | 1.0000 | 0.0702 | 0.9651 | 0.0174 | 0.0174 | 0.4833 | 0.5670 |
| `high_depth_complexity` | 1.5200 | 1.0000 | 0.3244 | 0.3508 | 0.3508 | 0.2983 | 0.4571 | 0.4956 |
| `curved_torus` | 0.2500 | 1.0000 | 0.1612 | 0.4750 | 0.4750 | 0.0500 | 0.5772 | 0.5631 |
| `ellipsoid_cluster` | 0.5091 | 0.3636 | 0.2154 | 0.6285 | 0.2884 | 0.0831 | 0.5716 | 0.6127 |

---

## 2. Leave-One-Mesh-Out (LOMO) Cross-Validation Results

For each fold m, the predictor is trained on the other 4 meshes and evaluated strictly on held-out mesh m:

| Held-Out Mesh | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio (C_pred/C_opt) | SAH Ratio (C_pred/C_SAH) | Regr % | Status |
|:---|---:|---:|---:|---:|---:|---:|---:|:---:|
| `bunny` | 80 | -1.4950 | -2.8151 | -0.8017 | 1.0328 | 1.0194 | 90.0% | FAIL |
| `elongated_diagonal` | 80 | -2.4017 | -6.9736 | -0.4055 | 1.0571 | 1.0396 | 80.0% | FAIL |
| `high_depth_complexity` | 80 | -13.5158 | -44.4570 | -23.0941 | 1.7562 | 1.6693 | 71.2% | FAIL |
| `curved_torus` | 80 | -2.3063 | -13.8560 | -0.9609 | 1.0480 | 1.0330 | 90.0% | FAIL |
| `ellipsoid_cluster` | 80 | -0.6603 | -0.7197 | -0.6831 | 1.0637 | 1.0244 | 77.5% | FAIL |

---

## 3. Aggregate Generalization Metrics

- **Mean LOMO Efficiency Ratio (eta_mean):** `-13.7643`
- **Pooled LOMO Efficiency Ratio (eta_pooled):** `-4.0758`
- **Average Cost Ratio (C_pred / C_opt):** `1.1916`
- **Average SAH Ratio (C_pred / C_SAH):** `1.1571`
- **Average Regression Rate:** `81.8%`
- **Views skipped (non-finite looked-up cost):** `0` (per fold: [0, 0, 0, 0, 0])

---

**Conclusion:** The neural predictor conditioned on 6D viewpoint and 8D geometry descriptors achieves an aggregate Leave-One-Mesh-Out efficiency ratio of **-13.7643** across 5 distinct geometries, against the required 0.20. Verdict FAIL: cross-mesh generalization is not confirmed.
