# Gate 1 — partitioner-gradient tournament

Net gain = `1 - C_oracle(variant, overhead included) / C_globalBest`. Gross gain = the same with layout overhead excluded (diagnostic). `globalBestSlot` is the single structure with the lowest total cost over the whole dataset, per workload — the status quo every variant must beat.


| variant | workload | depth | poses | oracle cost | global-best cost | net gain % | gross gain % | view-dep index | flat share | global-best slot | memory (B) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| whole-view_both | W_ray | pooled | 6144 | 335679268.000000 | 335679268.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 518112 |
| whole-view_both | W_ray | 0 | 1024 | 160127010.000000 | 160127010.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 518112 |
| whole-view_both | W_ray | 1 | 1024 | 110849235.600000 | 110849235.600000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 518112 |
| whole-view_both | W_ray | 2 | 1024 | 40682970.400000 | 40682970.400000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 518112 |
| whole-view_both | W_ray | 3 | 1024 | 12940613.600000 | 12940613.600000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 518112 |
| whole-view_both | W_ray | 4 | 1024 | 6343874.000000 | 6343874.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 518112 |
| whole-view_both | W_ray | 5 | 1024 | 4735564.400000 | 4735564.400000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 518112 |
| whole-view_both | W_cull | pooled | 6144 | 30274246.000000 | 30529536.000000 | 0.836207 | 0.836207 | 0.104329 | 0.899089 | 0 | 518112 |
| whole-view_both | W_cull | 0 | 1024 | 4832966.000000 | 5088256.000000 | 5.017240 | 5.017240 | 0.625977 | 0.394531 | 0 | 518112 |
| whole-view_both | W_cull | 1 | 1024 | 5088256.000000 | 5088256.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 518112 |
| whole-view_both | W_cull | 2 | 1024 | 5088256.000000 | 5088256.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 518112 |
| whole-view_both | W_cull | 3 | 1024 | 5088256.000000 | 5088256.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 518112 |
| whole-view_both | W_cull | 4 | 1024 | 5088256.000000 | 5088256.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 518112 |
| whole-view_both | W_cull | 5 | 1024 | 5088256.000000 | 5088256.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 518112 |

## Computed outcomes

- **whole-view_both / W_ray**: pooled net gain 0.000000% — NOTHING TO LEARN (below the threshold on every depth level)
- **whole-view_both / W_cull**: pooled net gain 0.836207% — KEPT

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

