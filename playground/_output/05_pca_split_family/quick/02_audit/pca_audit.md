# 05_pca_split_family - PCA headroom audit (G1, quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8_fam-pca.nospds`  
views: 240 (240 with a valid family-4 oracle)  
frame stability (min eigen gap / l0; recomputed from the mesh): **0.1751** (eigenvalues 0.002398, 0.001155, 0.0007353)  

**G1: mean per-view PCA headroom over SAH = -0.142 % (required >= 1.0 %)**

- pooled: 1 - sum(C_opt) / sum(C_SAH) = -2.190 %
- axis family (0) oracle, same views: mean 3.722 %
- views where the PCA oracle beats the axis oracle: 8/240
- recomputed headroom vs the sidecar's headroomPct: max |diff| 5.188e-07 pct-points

| shell | radius (from AABB centre) | views | mean PCA headroom % | mean axis headroom % |
|---:|---:|---:|---:|---:|
| 0 | 0.1499 | 40 | -2.431 | 3.013 |
| 1 | 0.2248 | 40 | -3.228 | 2.026 |
| 2 | 0.3747 | 40 | -1.246 | 4.268 |
| 3 | 0.7494 | 40 | 1.406 | 5.834 |
| 4 | 1.499 | 40 | 3.838 | 6.358 |
| 5 | 2.998 | 40 | 0.809 | 0.833 |
