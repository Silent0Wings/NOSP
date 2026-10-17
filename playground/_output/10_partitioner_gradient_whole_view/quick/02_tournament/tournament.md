# Gate 1 — partitioner-gradient tournament

Net gain = `1 - C_oracle(variant, overhead included) / C_globalBest`. Gross gain = the same with layout overhead excluded (diagnostic). `globalBestSlot` is the single structure with the lowest total cost over the whole dataset, per workload — the status quo every variant must beat.


| variant | workload | depth | poses | oracle cost | global-best cost | net gain % | gross gain % | view-dep index | flat share | global-best slot | memory (B) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| whole-view_both | W_ray | pooled | 32 | 160199.200000 | 160209.200000 | 0.006242 | 0.006242 | 0.312500 | 0.843750 | 1 | 518112 |
| whole-view_both | W_ray | 0 | 16 | 156007.200000 | 156007.200000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 518112 |
| whole-view_both | W_ray | 1 | 16 | 4192.000000 | 4202.000000 | 0.237982 | 0.237982 | 0.625000 | 0.687500 | 1 | 518112 |
| whole-view_both | W_cull | pooled | 32 | 154960.000000 | 159008.000000 | 2.545784 | 2.545784 | 0.312500 | 0.687500 | 0 | 518112 |
| whole-view_both | W_cull | 0 | 16 | 75456.000000 | 79504.000000 | 5.091568 | 5.091568 | 0.625000 | 0.375000 | 0 | 518112 |
| whole-view_both | W_cull | 1 | 16 | 79504.000000 | 79504.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 518112 |

## Computed outcomes

- **whole-view_both / W_ray**: pooled net gain 0.006242% — NOTHING TO LEARN (below the threshold on every depth level)
- **whole-view_both / W_cull**: pooled net gain 2.545784% — KEPT

**Recommendation (workload):** W_cull

## Bucket table

### whole-view_both

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

