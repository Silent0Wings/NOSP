# 05_pca_split_family - PCA headroom audit (G1, full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8_fam-pca.nospds`  
views: 6000 (6000 with a valid family-4 oracle)  
frame stability (min eigen gap / l0; recomputed from the mesh): **0.1751** (eigenvalues 0.002398, 0.001155, 0.0007353)  

**G1: mean per-view PCA headroom over SAH = -2.052 % (required >= 1.0 %)**

- pooled: 1 - sum(C_opt) / sum(C_SAH) = -3.061 %
- axis family (0) oracle, same views: mean 1.231 %
- views where the PCA oracle beats the axis oracle: 27/6000
- recomputed headroom vs the sidecar's headroomPct: max |diff| 5.753e-07 pct-points

| shell | radius (from AABB centre) | views | mean PCA headroom % | mean axis headroom % |
|---:|---:|---:|---:|---:|
| 0 | 0.1499 | 1000 | -2.952 | 2.197 |
| 1 | 0.2248 | 1000 | -3.631 | 0.829 |
| 2 | 0.3747 | 1000 | -3.304 | 0.679 |
| 3 | 0.7494 | 1000 | -2.248 | 1.032 |
| 4 | 1.499 | 1000 | -0.499 | 1.569 |
| 5 | 2.998 | 1000 | 0.325 | 1.080 |
