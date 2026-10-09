# Gate 1 — partitioner-gradient tournament

Net gain = `1 - C_oracle(variant, overhead included) / C_globalBest`. Gross gain = the same with layout overhead excluded (diagnostic). `globalBestSlot` is the single structure with the lowest total cost over the whole dataset, per workload — the status quo every variant must beat.

- `C_T2_S2_uniform`: global best taken from the whole-view baseline over the same poses (one structure, whole mesh, no layout overhead).
- `C_T2_S2_log`: global best taken from the whole-view baseline over the same poses (one structure, whole mesh, no layout overhead).
- `C_T2_S3_uniform`: global best taken from the whole-view baseline over the same poses (one structure, whole mesh, no layout overhead).
- `C_T2_S3_log`: global best taken from the whole-view baseline over the same poses (one structure, whole mesh, no layout overhead).
- `C_T2_S4_uniform`: global best taken from the whole-view baseline over the same poses (one structure, whole mesh, no layout overhead).
- `C_T2_S4_log`: global best taken from the whole-view baseline over the same poses (one structure, whole mesh, no layout overhead).
- `C_T4_S2_uniform`: global best taken from the whole-view baseline over the same poses (one structure, whole mesh, no layout overhead).
- `C_T4_S2_log`: global best taken from the whole-view baseline over the same poses (one structure, whole mesh, no layout overhead).
- `C_T4_S3_uniform`: global best taken from the whole-view baseline over the same poses (one structure, whole mesh, no layout overhead).
- `C_T4_S3_log`: global best taken from the whole-view baseline over the same poses (one structure, whole mesh, no layout overhead).
- `C_T4_S4_uniform`: global best taken from the whole-view baseline over the same poses (one structure, whole mesh, no layout overhead).
- `C_T4_S4_log`: global best taken from the whole-view baseline over the same poses (one structure, whole mesh, no layout overhead).

| variant | workload | depth | poses | oracle cost | global-best cost | net gain % | gross gain % | view-dep index | flat share | global-best slot | memory (B) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C_T2_S2_uniform | W_ray | pooled | 32 | 177781.600000 | 160209.200000 | -10.968409 | -7.519169 | 0.445312 | 0.921875 | 1 | 518112 |
| C_T2_S2_uniform | W_ray | 0 | 16 | 169471.600000 | 156007.200000 | -8.630627 | -7.714003 | 0.101562 | 0.898438 | 1 | 518112 |
| C_T2_S2_uniform | W_ray | 1 | 16 | 8310.000000 | 4202.000000 | -97.762970 | -0.285578 | 0.789062 | 0.945312 | 1 | 518112 |
| C_T2_S2_uniform | W_cull | pooled | 32 | 265442.000000 | 159008.000000 | -66.936255 | -53.280338 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S2_uniform | W_cull | 0 | 16 | 120490.000000 | 79504.000000 | -51.552123 | -39.624421 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S2_uniform | W_cull | 1 | 16 | 144952.000000 | 79504.000000 | -82.320386 | -66.936255 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S2_log | W_ray | pooled | 32 | 186353.000000 | 160209.200000 | -16.318539 | -12.266961 | 0.406250 | 0.953125 | 1 | 518112 |
| C_T2_S2_log | W_ray | 0 | 16 | 178039.000000 | 156007.200000 | -14.122297 | -12.587111 | 0.039062 | 0.960938 | 1 | 518112 |
| C_T2_S2_log | W_ray | 1 | 16 | 8314.000000 | 4202.000000 | -97.858163 | -0.380771 | 0.773438 | 0.945312 | 1 | 518112 |
| C_T2_S2_log | W_cull | pooled | 32 | 259666.000000 | 159008.000000 | -63.303733 | -50.560978 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S2_log | W_cull | 0 | 16 | 114573.000000 | 79504.000000 | -44.109730 | -33.969360 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S2_log | W_cull | 1 | 16 | 145093.000000 | 79504.000000 | -82.497736 | -67.152596 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S3_uniform | W_ray | pooled | 32 | 195885.600000 | 160209.200000 | -22.268634 | -15.030597 | 0.528646 | 0.903646 | 1 | 518112 |
| C_T2_S3_uniform | W_ray | 0 | 16 | 183477.600000 | 156007.200000 | -17.608418 | -15.426467 | 0.182292 | 0.848958 | 1 | 518112 |
| C_T2_S3_uniform | W_ray | 1 | 16 | 12408.000000 | 4202.000000 | -195.287958 | -0.333175 | 0.875000 | 0.958333 | 1 | 518112 |
| C_T2_S3_uniform | W_cull | pooled | 32 | 293331.000000 | 159008.000000 | -84.475624 | -67.450065 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S3_uniform | W_cull | 0 | 16 | 133513.000000 | 79504.000000 | -67.932431 | -52.977209 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S3_uniform | W_cull | 1 | 16 | 159818.000000 | 79504.000000 | -101.018817 | -81.922922 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S3_log | W_ray | pooled | 32 | 208605.000000 | 160209.200000 | -30.207878 | -22.006726 | 0.507812 | 0.924479 | 1 | 518112 |
| C_T2_S3_log | W_ray | 0 | 16 | 196205.000000 | 156007.200000 | -25.766631 | -22.595624 | 0.135417 | 0.885417 | 1 | 518112 |
| C_T2_S3_log | W_ray | 1 | 16 | 12400.000000 | 4202.000000 | -195.097573 | -0.142789 | 0.880208 | 0.963542 | 1 | 518112 |
| C_T2_S3_log | W_cull | pooled | 32 | 285872.000000 | 159008.000000 | -79.784665 | -63.621327 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S3_log | W_cull | 0 | 16 | 125987.000000 | 79504.000000 | -58.466241 | -45.435450 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S3_log | W_cull | 1 | 16 | 159885.000000 | 79504.000000 | -101.103089 | -81.807205 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S4_uniform | W_ray | pooled | 32 | 213281.600000 | 160209.200000 | -33.126937 | -22.126320 | 0.533203 | 0.917969 | 1 | 518112 |
| C_T2_S4_uniform | W_ray | 0 | 16 | 196779.600000 | 156007.200000 | -26.134948 | -22.714593 | 0.171875 | 0.863281 | 1 | 518112 |
| C_T2_S4_uniform | W_ray | 1 | 16 | 16502.000000 | 4202.000000 | -292.717753 | -0.285578 | 0.894531 | 0.972656 | 1 | 518112 |
| C_T2_S4_uniform | W_cull | pooled | 32 | 315904.000000 | 159008.000000 | -98.671765 | -78.500453 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S4_uniform | W_cull | 0 | 16 | 143381.000000 | 79504.000000 | -80.344385 | -62.852184 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S4_uniform | W_cull | 1 | 16 | 172523.000000 | 79504.000000 | -116.999145 | -94.148722 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S4_log | W_ray | pooled | 32 | 225321.600000 | 160209.200000 | -40.642110 | -28.259551 | 0.521484 | 0.929688 | 1 | 518112 |
| C_T2_S4_log | W_ray | 0 | 16 | 208815.600000 | 156007.200000 | -33.849976 | -29.010456 | 0.156250 | 0.886719 | 1 | 518112 |
| C_T2_S4_log | W_ray | 1 | 16 | 16506.000000 | 4202.000000 | -292.812946 | -0.380771 | 0.886719 | 0.972656 | 1 | 518112 |
| C_T2_S4_log | W_cull | pooled | 32 | 309669.000000 | 159008.000000 | -94.750579 | -75.528904 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S4_log | W_cull | 0 | 16 | 137270.000000 | 79504.000000 | -72.657979 | -57.015999 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S4_log | W_cull | 1 | 16 | 172399.000000 | 79504.000000 | -116.843178 | -94.041809 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S2_uniform | W_ray | pooled | 32 | 177623.600000 | 160209.200000 | -10.869788 | -7.420548 | 0.590820 | 0.877930 | 1 | 518112 |
| C_T4_S2_uniform | W_ray | 0 | 16 | 169313.600000 | 156007.200000 | -8.529350 | -7.612726 | 0.234375 | 0.769531 | 1 | 518112 |
| C_T4_S2_uniform | W_ray | 1 | 16 | 8310.000000 | 4202.000000 | -97.762970 | -0.285578 | 0.947266 | 0.986328 | 1 | 518112 |
| C_T4_S2_uniform | W_cull | pooled | 32 | 336236.000000 | 159008.000000 | -111.458543 | -89.333241 | 0.625000 | 0.375000 | 0 | 518112 |
| C_T4_S2_uniform | W_cull | 0 | 16 | 190900.000000 | 79504.000000 | -140.113705 | -111.730227 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S2_uniform | W_cull | 1 | 16 | 145336.000000 | 79504.000000 | -82.803381 | -66.936255 | 0.250000 | 0.750000 | 0 | 518112 |
| C_T4_S2_log | W_ray | pooled | 32 | 186151.400000 | 160209.200000 | -16.192703 | -12.141125 | 0.546875 | 0.919922 | 1 | 518112 |
| C_T4_S2_log | W_ray | 0 | 16 | 177837.400000 | 156007.200000 | -13.993072 | -12.457887 | 0.150391 | 0.853516 | 1 | 518112 |
| C_T4_S2_log | W_ray | 1 | 16 | 8314.000000 | 4202.000000 | -97.858163 | -0.380771 | 0.943359 | 0.986328 | 1 | 518112 |
| C_T4_S2_log | W_cull | pooled | 32 | 328283.000000 | 159008.000000 | -106.456908 | -85.271810 | 0.625000 | 0.375000 | 0 | 518112 |
| C_T4_S2_log | W_cull | 0 | 16 | 182806.000000 | 79504.000000 | -129.933085 | -103.391024 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S2_log | W_cull | 1 | 16 | 145477.000000 | 79504.000000 | -82.980731 | -67.152596 | 0.250000 | 0.750000 | 0 | 518112 |
| C_T4_S3_uniform | W_ray | pooled | 32 | 195660.800000 | 160209.200000 | -22.128317 | -14.890281 | 0.641927 | 0.848307 | 1 | 518112 |
| C_T4_S3_uniform | W_ray | 0 | 16 | 183252.800000 | 156007.200000 | -17.464322 | -15.282372 | 0.315104 | 0.707031 | 1 | 518112 |
| C_T4_S3_uniform | W_ray | 1 | 16 | 12408.000000 | 4202.000000 | -195.287958 | -0.333175 | 0.968750 | 0.989583 | 1 | 518112 |
| C_T4_S3_uniform | W_cull | pooled | 32 | 372581.000000 | 159008.000000 | -134.315883 | -108.265622 | 0.625000 | 0.375000 | 0 | 518112 |
| C_T4_S3_uniform | W_cull | 0 | 16 | 212187.000000 | 79504.000000 | -166.888458 | -134.608322 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S3_uniform | W_cull | 1 | 16 | 160394.000000 | 79504.000000 | -101.743309 | -81.922922 | 0.250000 | 0.750000 | 0 | 518112 |
| C_T4_S3_log | W_ray | pooled | 32 | 207980.600000 | 160209.200000 | -29.818138 | -21.616986 | 0.613932 | 0.889323 | 1 | 518112 |
| C_T4_S3_log | W_ray | 0 | 16 | 195580.600000 | 156007.200000 | -25.366393 | -22.195386 | 0.257812 | 0.787760 | 1 | 518112 |
| C_T4_S3_log | W_ray | 1 | 16 | 12400.000000 | 4202.000000 | -195.097573 | -0.142789 | 0.970052 | 0.990885 | 1 | 518112 |
| C_T4_S3_log | W_cull | pooled | 32 | 363120.000000 | 159008.000000 | -128.365868 | -103.263987 | 0.625000 | 0.375000 | 0 | 518112 |
| C_T4_S3_log | W_cull | 0 | 16 | 202659.000000 | 79504.000000 | -154.904156 | -124.720769 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S3_log | W_cull | 1 | 16 | 160461.000000 | 79504.000000 | -101.827581 | -81.807205 | 0.250000 | 0.750000 | 0 | 518112 |
| C_T4_S4_uniform | W_ray | pooled | 32 | 212438.800000 | 160209.200000 | -32.600874 | -21.600258 | 0.664551 | 0.841309 | 1 | 518112 |
| C_T4_S4_uniform | W_ray | 0 | 16 | 195936.800000 | 156007.200000 | -25.594716 | -22.174361 | 0.355469 | 0.689453 | 1 | 518112 |
| C_T4_S4_uniform | W_ray | 1 | 16 | 16502.000000 | 4202.000000 | -292.717753 | -0.285578 | 0.973633 | 0.993164 | 1 | 518112 |
| C_T4_S4_uniform | W_cull | pooled | 32 | 403999.000000 | 159008.000000 | -154.074638 | -124.366070 | 0.625000 | 0.375000 | 0 | 518112 |
| C_T4_S4_uniform | W_cull | 0 | 16 | 230708.000000 | 79504.000000 | -190.184142 | -154.583417 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S4_uniform | W_cull | 1 | 16 | 173291.000000 | 79504.000000 | -117.965134 | -94.148722 | 0.250000 | 0.750000 | 0 | 518112 |
| C_T4_S4_log | W_ray | pooled | 32 | 224596.400000 | 160209.200000 | -40.189452 | -27.806892 | 0.649414 | 0.872559 | 1 | 518112 |
| C_T4_S4_log | W_ray | 0 | 16 | 208090.400000 | 156007.200000 | -33.385126 | -28.545606 | 0.327148 | 0.751953 | 1 | 518112 |
| C_T4_S4_log | W_ray | 1 | 16 | 16506.000000 | 4202.000000 | -292.812946 | -0.380771 | 0.971680 | 0.993164 | 1 | 518112 |
| C_T4_S4_log | W_cull | pooled | 32 | 394145.000000 | 159008.000000 | -147.877465 | -119.242428 | 0.625000 | 0.375000 | 0 | 518112 |
| C_T4_S4_log | W_cull | 0 | 16 | 220978.000000 | 79504.000000 | -177.945764 | -144.443047 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S4_log | W_cull | 1 | 16 | 173167.000000 | 79504.000000 | -117.809167 | -94.041809 | 0.250000 | 0.750000 | 0 | 518112 |

## Computed outcomes

- **C_T2_S2_uniform / W_ray**: pooled net gain -10.968409% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S2_uniform / W_cull**: pooled net gain -66.936255% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S2_log / W_ray**: pooled net gain -16.318539% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S2_log / W_cull**: pooled net gain -63.303733% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S3_uniform / W_ray**: pooled net gain -22.268634% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S3_uniform / W_cull**: pooled net gain -84.475624% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S3_log / W_ray**: pooled net gain -30.207878% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S3_log / W_cull**: pooled net gain -79.784665% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S4_uniform / W_ray**: pooled net gain -33.126937% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S4_uniform / W_cull**: pooled net gain -98.671765% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S4_log / W_ray**: pooled net gain -40.642110% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S4_log / W_cull**: pooled net gain -94.750579% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S2_uniform / W_ray**: pooled net gain -10.869788% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S2_uniform / W_cull**: pooled net gain -111.458543% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S2_log / W_ray**: pooled net gain -16.192703% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S2_log / W_cull**: pooled net gain -106.456908% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S3_uniform / W_ray**: pooled net gain -22.128317% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S3_uniform / W_cull**: pooled net gain -134.315883% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S3_log / W_ray**: pooled net gain -29.818138% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S3_log / W_cull**: pooled net gain -128.365868% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S4_uniform / W_ray**: pooled net gain -32.600874% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S4_uniform / W_cull**: pooled net gain -154.074638% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S4_log / W_ray**: pooled net gain -40.189452% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S4_log / W_cull**: pooled net gain -147.877465% — NOTHING TO LEARN (below the threshold on every depth level)

**Recommendation (workload):** none

> Every (variant, workload) pair is NOTHING TO LEARN. Per-view structure switching has no value on this mesh under either workload with the structures measured here. No model is trained. This is a valid closing result.

## Bucket table

### C_T2_S2_uniform

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

### C_T2_S2_log

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

### C_T2_S3_uniform

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

### C_T2_S3_log

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

### C_T2_S4_uniform

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

### C_T2_S4_log

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

### C_T4_S2_uniform

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

### C_T4_S2_log

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

### C_T4_S3_uniform

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

### C_T4_S3_log

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

### C_T4_S4_uniform

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

### C_T4_S4_log

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

