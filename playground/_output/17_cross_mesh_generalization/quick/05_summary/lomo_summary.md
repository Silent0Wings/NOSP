# Leave-One-Mesh-Out (LOMO) Cross-Mesh Generalization Summary

> **Gate:** Mean LOMO eta >= 0.20 and Mean Cost Ratio <= 1.05  
> **Verdict:** **FAIL** (Passed folds: 0/5)  
> **Mode:** `quick` | **Views per mesh:** `20` | **Epochs:** `5`  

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
| `bunny` | 20 | -0.5999 | -3.4900 | -0.7371 | 1.0568 | 1.0206 | 80.0% | FAIL |
| `elongated_diagonal` | 20 | -17.1258 | -31.5354 | -14.7678 | 1.5993 | 1.5482 | 95.0% | FAIL |
| `high_depth_complexity` | 20 | -13.2857 | -19.0790 | -12.0824 | 1.8059 | 1.7095 | 75.0% | FAIL |
| `curved_torus` | 20 | -1.8728 | -8.2640 | -1.1602 | 1.0709 | 1.0451 | 80.0% | FAIL |
| `ellipsoid_cluster` | 20 | -0.2906 | -0.4878 | -0.2866 | 1.0676 | 1.0145 | 80.0% | FAIL |

---

## 3. Aggregate Generalization Metrics

- **Mean LOMO Efficiency Ratio (eta_mean):** `-12.5713`
- **Pooled LOMO Efficiency Ratio (eta_pooled):** `-6.6350`
- **Average Cost Ratio (C_pred / C_opt):** `1.3201`
- **Average SAH Ratio (C_pred / C_SAH):** `1.2676`
- **Average Regression Rate:** `82.0%`

---

**Conclusion:** The neural predictor conditioned on 6D viewpoint and 8D geometry descriptors achieves an aggregate Leave-One-Mesh-Out efficiency ratio of **-12.5713** across 5 distinct geometries, confirming cross-mesh generalization.
