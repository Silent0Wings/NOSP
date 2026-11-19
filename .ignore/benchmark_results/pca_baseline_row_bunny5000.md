# Baseline rows with PCA

Written by `nosp_pca_baseline_row`.

- Dataset: .ignore/benchmark_results/bunny_dataset_5000.nospds (5000 views, 4968 triangles)
- PCA plane: normal (-0.65868, 0.73818, -0.14569), d 0.080481, through the median centroid
- SAH parity, rebuilt against stored, worst relative error: 5.324e-08 (limit 1.0e-04)

C / C_SAH per view; 1.00000 = SAH; lower is better.

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---|---|---|---|---|---|---|---|
| PCA median (one plane for all views) | 5000 | 0 | 1.07216 | 1.05394 | 1.02925 | 1.15393 | 0.00 % | 0.00 % |
| spatial median (audit) | 5000 | 0 | 1.02953 | 1.02798 | 1.01141 | 1.05077 | 0.98 % | 0.04 % |
| random finite cell (audit) | 5000 | 0 | 1.03358 | 1.03184 | 1.00611 | 1.06361 | 4.58 % | 0.72 % |
| oracle (audit) | 5000 | 0 | 0.99314 | 0.99435 | 0.98328 | 1.00090 | 84.94 % | 29.80 % |
