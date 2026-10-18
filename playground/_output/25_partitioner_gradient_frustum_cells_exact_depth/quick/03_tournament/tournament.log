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
| C_T2_S2_uniform | W_ray | pooled | 32 | 176830.400000 | 160209.200000 | -10.374685 | -6.949164 | 0.449219 | 0.917969 | 1 | 518112 |
| C_T2_S2_uniform | W_ray | 0 | 16 | 168514.400000 | 156007.200000 | -8.017066 | -7.124799 | 0.117188 | 0.890625 | 1 | 518112 |
| C_T2_S2_uniform | W_ray | 1 | 16 | 8316.000000 | 4202.000000 | -97.905759 | -0.428367 | 0.781250 | 0.945312 | 1 | 518112 |
| C_T2_S2_uniform | W_cull | pooled | 32 | 265992.000000 | 159008.000000 | -67.282149 | -53.668998 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S2_uniform | W_cull | 0 | 16 | 120495.000000 | 79504.000000 | -51.558412 | -39.853341 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S2_uniform | W_cull | 1 | 16 | 145497.000000 | 79504.000000 | -83.005886 | -67.484655 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S2_log | W_ray | pooled | 32 | 180560.400000 | 160209.200000 | -12.702891 | -9.073886 | 0.445312 | 0.925781 | 1 | 518112 |
| C_T2_S2_log | W_ray | 0 | 16 | 172246.400000 | 156007.200000 | -10.409263 | -9.308032 | 0.101562 | 0.906250 | 1 | 518112 |
| C_T2_S2_log | W_ray | 1 | 16 | 8314.000000 | 4202.000000 | -97.858163 | -0.380771 | 0.789062 | 0.945312 | 1 | 518112 |
| C_T2_S2_log | W_cull | pooled | 32 | 264455.000000 | 159008.000000 | -66.315531 | -53.049532 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S2_log | W_cull | 0 | 16 | 118745.000000 | 79504.000000 | -49.357265 | -38.336436 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S2_log | W_cull | 1 | 16 | 145710.000000 | 79504.000000 | -83.273798 | -67.762628 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S3_uniform | W_ray | pooled | 32 | 194146.000000 | 160209.200000 | -21.182803 | -14.150748 | 0.497396 | 0.906250 | 1 | 518112 |
| C_T2_S3_uniform | W_ray | 0 | 16 | 181726.000000 | 156007.200000 | -16.485649 | -14.515228 | 0.156250 | 0.848958 | 1 | 518112 |
| C_T2_S3_uniform | W_ray | 1 | 16 | 12420.000000 | 4202.000000 | -195.573536 | -0.618753 | 0.838542 | 0.963542 | 1 | 518112 |
| C_T2_S3_uniform | W_cull | pooled | 32 | 301367.000000 | 159008.000000 | -89.529458 | -71.127868 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S3_uniform | W_cull | 0 | 16 | 136802.000000 | 79504.000000 | -72.069330 | -56.107869 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S3_uniform | W_cull | 1 | 16 | 164565.000000 | 79504.000000 | -106.989585 | -86.147867 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S3_log | W_ray | pooled | 32 | 204992.400000 | 160209.200000 | -27.952952 | -20.545137 | 0.466146 | 0.945312 | 1 | 518112 |
| C_T2_S3_log | W_ray | 0 | 16 | 192578.400000 | 156007.200000 | -23.441995 | -21.085693 | 0.083333 | 0.921875 | 1 | 518112 |
| C_T2_S3_log | W_ray | 1 | 16 | 12414.000000 | 4202.000000 | -195.430747 | -0.475964 | 0.848958 | 0.968750 | 1 | 518112 |
| C_T2_S3_log | W_cull | pooled | 32 | 299376.000000 | 159008.000000 | -88.277319 | -70.383251 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S3_log | W_cull | 0 | 16 | 134510.000000 | 79504.000000 | -69.186456 | -54.051368 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S3_log | W_cull | 1 | 16 | 164866.000000 | 79504.000000 | -107.368183 | -86.715134 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S4_uniform | W_ray | pooled | 32 | 213036.200000 | 160209.200000 | -32.973762 | -22.333299 | 0.531250 | 0.906250 | 1 | 518112 |
| C_T2_S4_uniform | W_ray | 0 | 16 | 196518.200000 | 156007.200000 | -25.967391 | -22.916891 | 0.179688 | 0.847656 | 1 | 518112 |
| C_T2_S4_uniform | W_ray | 1 | 16 | 16518.000000 | 4202.000000 | -293.098525 | -0.666349 | 0.882812 | 0.964844 | 1 | 518112 |
| C_T2_S4_uniform | W_cull | pooled | 32 | 335388.000000 | 159008.000000 | -110.925236 | -88.137075 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S4_uniform | W_cull | 0 | 16 | 151895.000000 | 79504.000000 | -91.053280 | -71.541055 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S4_uniform | W_cull | 1 | 16 | 183493.000000 | 79504.000000 | -130.797193 | -104.733095 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S4_log | W_ray | pooled | 32 | 227214.600000 | 160209.200000 | -41.823691 | -30.546560 | 0.498047 | 0.929688 | 1 | 518112 |
| C_T2_S4_log | W_ray | 0 | 16 | 210698.600000 | 156007.200000 | -35.056972 | -31.352656 | 0.113281 | 0.890625 | 1 | 518112 |
| C_T2_S4_log | W_ray | 1 | 16 | 16516.000000 | 4202.000000 | -293.050928 | -0.618753 | 0.882812 | 0.968750 | 1 | 518112 |
| C_T2_S4_log | W_cull | pooled | 32 | 332230.000000 | 159008.000000 | -108.939173 | -86.737774 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S4_log | W_cull | 0 | 16 | 148863.000000 | 79504.000000 | -87.239636 | -68.888358 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T2_S4_log | W_cull | 1 | 16 | 183367.000000 | 79504.000000 | -130.638710 | -104.587191 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S2_uniform | W_ray | pooled | 32 | 176760.800000 | 160209.200000 | -10.331242 | -6.905721 | 0.587891 | 0.879883 | 1 | 518112 |
| C_T4_S2_uniform | W_ray | 0 | 16 | 168444.800000 | 156007.200000 | -7.972453 | -7.080186 | 0.230469 | 0.773438 | 1 | 518112 |
| C_T4_S2_uniform | W_ray | 1 | 16 | 8316.000000 | 4202.000000 | -97.905759 | -0.428367 | 0.945312 | 0.986328 | 1 | 518112 |
| C_T4_S2_uniform | W_cull | pooled | 32 | 336340.000000 | 159008.000000 | -111.523948 | -89.471599 | 0.625000 | 0.375000 | 0 | 518112 |
| C_T4_S2_uniform | W_cull | 0 | 16 | 190459.000000 | 79504.000000 | -139.559016 | -111.458543 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S2_uniform | W_cull | 1 | 16 | 145881.000000 | 79504.000000 | -83.488881 | -67.484655 | 0.250000 | 0.750000 | 0 | 518112 |
| C_T4_S2_log | W_ray | pooled | 32 | 180455.600000 | 160209.200000 | -12.637476 | -9.008471 | 0.577148 | 0.891602 | 1 | 518112 |
| C_T4_S2_log | W_ray | 0 | 16 | 172141.600000 | 156007.200000 | -10.342087 | -9.240856 | 0.207031 | 0.796875 | 1 | 518112 |
| C_T4_S2_log | W_ray | 1 | 16 | 8314.000000 | 4202.000000 | -97.858163 | -0.380771 | 0.947266 | 0.986328 | 1 | 518112 |
| C_T4_S2_log | W_cull | pooled | 32 | 334666.000000 | 159008.000000 | -110.471171 | -88.755912 | 0.625000 | 0.375000 | 0 | 518112 |
| C_T4_S2_log | W_cull | 0 | 16 | 188572.000000 | 79504.000000 | -137.185550 | -109.749195 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S2_log | W_cull | 1 | 16 | 146094.000000 | 79504.000000 | -83.756792 | -67.762628 | 0.250000 | 0.750000 | 0 | 518112 |
| C_T4_S3_uniform | W_ray | pooled | 32 | 193867.600000 | 160209.200000 | -21.009031 | -13.976975 | 0.636068 | 0.847005 | 1 | 518112 |
| C_T4_S3_uniform | W_ray | 0 | 16 | 181447.600000 | 156007.200000 | -16.307196 | -14.336774 | 0.312500 | 0.703125 | 1 | 518112 |
| C_T4_S3_uniform | W_ray | 1 | 16 | 12420.000000 | 4202.000000 | -195.573536 | -0.618753 | 0.959635 | 0.990885 | 1 | 518112 |
| C_T4_S3_uniform | W_cull | pooled | 32 | 382282.000000 | 159008.000000 | -140.416834 | -112.915702 | 0.625000 | 0.375000 | 0 | 518112 |
| C_T4_S3_uniform | W_cull | 0 | 16 | 217141.000000 | 79504.000000 | -173.119591 | -139.683538 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S3_uniform | W_cull | 1 | 16 | 165141.000000 | 79504.000000 | -107.714077 | -86.147867 | 0.250000 | 0.750000 | 0 | 518112 |
| C_T4_S3_log | W_ray | pooled | 32 | 204724.000000 | 160209.200000 | -27.785421 | -20.377606 | 0.603516 | 0.875651 | 1 | 518112 |
| C_T4_S3_log | W_ray | 0 | 16 | 192310.000000 | 156007.200000 | -23.269952 | -20.913650 | 0.244792 | 0.759115 | 1 | 518112 |
| C_T4_S3_log | W_ray | 1 | 16 | 12414.000000 | 4202.000000 | -195.430747 | -0.475964 | 0.962240 | 0.992188 | 1 | 518112 |
| C_T4_S3_log | W_cull | pooled | 32 | 380389.000000 | 159008.000000 | -139.226328 | -112.265421 | 0.625000 | 0.375000 | 0 | 518112 |
| C_T4_S3_log | W_cull | 0 | 16 | 214947.000000 | 79504.000000 | -170.359982 | -137.815707 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S3_log | W_cull | 1 | 16 | 165442.000000 | 79504.000000 | -108.092675 | -86.715134 | 0.250000 | 0.750000 | 0 | 518112 |
| C_T4_S4_uniform | W_ray | pooled | 32 | 212753.800000 | 160209.200000 | -32.797492 | -22.157030 | 0.661133 | 0.834961 | 1 | 518112 |
| C_T4_S4_uniform | W_ray | 0 | 16 | 196235.800000 | 156007.200000 | -25.786374 | -22.735874 | 0.351562 | 0.678711 | 1 | 518112 |
| C_T4_S4_uniform | W_ray | 1 | 16 | 16518.000000 | 4202.000000 | -293.098525 | -0.666349 | 0.970703 | 0.991211 | 1 | 518112 |
| C_T4_S4_uniform | W_cull | pooled | 32 | 426149.000000 | 159008.000000 | -168.004754 | -135.661728 | 0.625000 | 0.375000 | 0 | 518112 |
| C_T4_S4_uniform | W_cull | 0 | 16 | 241888.000000 | 79504.000000 | -204.246327 | -166.590360 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S4_uniform | W_cull | 1 | 16 | 184261.000000 | 79504.000000 | -131.763182 | -104.733095 | 0.250000 | 0.750000 | 0 | 518112 |
| C_T4_S4_log | W_ray | pooled | 32 | 226679.000000 | 160209.200000 | -41.489378 | -30.212247 | 0.632812 | 0.855469 | 1 | 518112 |
| C_T4_S4_log | W_ray | 0 | 16 | 210163.000000 | 156007.200000 | -34.713654 | -31.009338 | 0.294922 | 0.718750 | 1 | 518112 |
| C_T4_S4_log | W_ray | 1 | 16 | 16516.000000 | 4202.000000 | -293.050928 | -0.618753 | 0.970703 | 0.992188 | 1 | 518112 |
| C_T4_S4_log | W_cull | pooled | 32 | 424913.000000 | 159008.000000 | -167.227435 | -135.312689 | 0.625000 | 0.375000 | 0 | 518112 |
| C_T4_S4_log | W_cull | 0 | 16 | 240778.000000 | 79504.000000 | -202.850171 | -166.038187 | 1.000000 | 0.000000 | 0 | 518112 |
| C_T4_S4_log | W_cull | 1 | 16 | 184135.000000 | 79504.000000 | -131.604699 | -104.587191 | 0.250000 | 0.750000 | 0 | 518112 |

## Computed outcomes

- **C_T2_S2_uniform / W_ray**: pooled net gain -10.374685% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S2_uniform / W_cull**: pooled net gain -67.282149% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S2_log / W_ray**: pooled net gain -12.702891% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S2_log / W_cull**: pooled net gain -66.315531% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S3_uniform / W_ray**: pooled net gain -21.182803% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S3_uniform / W_cull**: pooled net gain -89.529458% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S3_log / W_ray**: pooled net gain -27.952952% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S3_log / W_cull**: pooled net gain -88.277319% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S4_uniform / W_ray**: pooled net gain -32.973762% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S4_uniform / W_cull**: pooled net gain -110.925236% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S4_log / W_ray**: pooled net gain -41.823691% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T2_S4_log / W_cull**: pooled net gain -108.939173% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S2_uniform / W_ray**: pooled net gain -10.331242% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S2_uniform / W_cull**: pooled net gain -111.523948% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S2_log / W_ray**: pooled net gain -12.637476% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S2_log / W_cull**: pooled net gain -110.471171% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S3_uniform / W_ray**: pooled net gain -21.009031% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S3_uniform / W_cull**: pooled net gain -140.416834% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S3_log / W_ray**: pooled net gain -27.785421% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S3_log / W_cull**: pooled net gain -139.226328% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S4_uniform / W_ray**: pooled net gain -32.797492% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S4_uniform / W_cull**: pooled net gain -168.004754% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S4_log / W_ray**: pooled net gain -41.489378% — NOTHING TO LEARN (below the threshold on every depth level)
- **C_T4_S4_log / W_cull**: pooled net gain -167.227435% — NOTHING TO LEARN (below the threshold on every depth level)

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

