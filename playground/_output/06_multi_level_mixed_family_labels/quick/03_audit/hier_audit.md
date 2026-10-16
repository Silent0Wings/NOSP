# 06_multi_level_mixed_family_labels - hierarchical headroom audit (G1, quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_fixed.nospds`  
labels: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_fixed.nospds.d3_all.hier`  
views: 40  

| tree | views | mean C/C_SAH | mean headroom % | pooled headroom % |
|---|---:|---:|---:|---:|
| label depth <= 1 | 40 | 0.95566 | 4.434 | 4.419 |
| label depth <= 2 | 40 | 0.93467 | 6.533 | 6.498 |
| label depth <= 3 | 40 | 0.91812 | 8.188 | 8.108 |

**G1: mean per-view headroom of the full label tree over SAH = 8.188 % (required >= 1.0 %)**

Per-depth family wins (internal nodes):

| depth | axis | view_depth | camera_frame | free_oriented | pca |
|---:|---:|---:|---:|---:|---:|
| 0 | 30 | 0 | 1 | 9 | 0 |
| 1 | 48 | 1 | 5 | 20 | 6 |
| 2 | 94 | 1 | 10 | 42 | 13 |
