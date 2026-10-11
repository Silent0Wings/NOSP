# 06_multi_level_mixed_family_labels - hierarchical headroom audit (G1, full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_fixed.nospds`  
labels: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_fixed.nospds.d3_all.hier`  
views: 1000  

| tree | views | mean C/C_SAH | mean headroom % | pooled headroom % |
|---|---:|---:|---:|---:|
| label depth <= 1 | 1000 | 0.99282 | 0.718 | 0.688 |
| label depth <= 2 | 1000 | 0.98527 | 1.473 | 1.434 |
| label depth <= 3 | 1000 | 0.97810 | 2.190 | 2.154 |

**G1: mean per-view headroom of the full label tree over SAH = 2.190 % (required >= 1.0 %)**

Per-depth family wins (internal nodes):

| depth | axis | view_depth | camera_frame | free_oriented | pca |
|---:|---:|---:|---:|---:|---:|
| 0 | 826 | 1 | 16 | 157 | 0 |
| 1 | 1288 | 2 | 53 | 484 | 173 |
| 2 | 2563 | 10 | 145 | 996 | 286 |
