# Gate 1 — partitioner-gradient tournament

Net gain = `1 - C_oracle(variant, overhead included) / C_globalBest`. Gross gain = the same with layout overhead excluded (diagnostic). `globalBestSlot` is the single structure with the lowest total cost over the whole dataset, per workload — the status quo every variant must beat.

| variant | workload | depth | poses | oracle cost | global-best cost | net gain % | gross gain % | view-dep index | flat share | global-best slot | memory (B) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A3 | W_ray | pooled | 3072 | 41951766.400000 | 41951836.000000 | 0.000166 | 0.000166 | 0.011068 | 0.999674 | 1 | 518112 |
| A3 | W_ray | 0 | 512 | 20016792.400000 | 20016792.400000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 518112 |
| A3 | W_ray | 1 | 512 | 13863482.400000 | 13863482.400000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 518112 |
| A3 | W_ray | 2 | 512 | 5072387.600000 | 5072387.600000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 518112 |
| A3 | W_ray | 3 | 512 | 1608492.800000 | 1608492.800000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 518112 |
| A3 | W_ray | 4 | 512 | 797035.600000 | 797035.600000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 518112 |
| A3 | W_ray | 5 | 512 | 593575.600000 | 593645.200000 | 0.011724 | 0.011724 | 0.066406 | 0.998047 | 1 | 518112 |
| A3 | W_cull | pooled | 3072 | 15136828.000000 | 15264768.000000 | 0.838139 | 0.838139 | 0.104492 | 0.898438 | 0 | 518112 |
| A3 | W_cull | 0 | 512 | 2416188.000000 | 2544128.000000 | 5.028835 | 5.028835 | 0.626953 | 0.390625 | 0 | 518112 |
| A3 | W_cull | 1 | 512 | 2544128.000000 | 2544128.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 518112 |
| A3 | W_cull | 2 | 512 | 2544128.000000 | 2544128.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 518112 |
| A3 | W_cull | 3 | 512 | 2544128.000000 | 2544128.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 518112 |
| A3 | W_cull | 4 | 512 | 2544128.000000 | 2544128.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 518112 |
| A3 | W_cull | 5 | 512 | 2544128.000000 | 2544128.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 518112 |

## Computed outcomes

- **A3 / W_ray**: pooled net gain 0.000166% — NOTHING TO LEARN (below the threshold on every depth level)
- **A3 / W_cull**: pooled net gain 0.838139% — KEPT

**Recommendation (workload):** W_cull

## Bucket table

### A3

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

