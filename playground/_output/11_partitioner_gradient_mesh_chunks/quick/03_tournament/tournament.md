# Gate 1 — partitioner-gradient tournament

Net gain = `1 - C_oracle(variant, overhead included) / C_globalBest`. Gross gain = the same with layout overhead excluded (diagnostic). `globalBestSlot` is the single structure with the lowest total cost over the whole dataset, per workload — the status quo every variant must beat.

| variant | workload | depth | poses | oracle cost | global-best cost | net gain % | gross gain % | view-dep index | flat share | global-best slot | memory (B) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| k2 | W_ray | pooled | 32 | 239700.600000 | 239722.200000 | 0.009010 | 0.009088 | 0.050781 | 0.960938 | 1 | 538276 |
| k2 | W_ray | 0 | 16 | 220498.600000 | 220498.600000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 1 | 538276 |
| k2 | W_ray | 1 | 16 | 19202.000000 | 19223.600000 | 0.112362 | 0.118684 | 0.101562 | 0.921875 | 1 | 538276 |
| k2 | W_cull | pooled | 32 | 1274112.000000 | 1274112.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 538276 |
| k2 | W_cull | 0 | 16 | 637056.000000 | 637056.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 538276 |
| k2 | W_cull | 1 | 16 | 637056.000000 | 637056.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 538276 |
| k3 | W_ray | pooled | 32 | 315321.800000 | 315546.200000 | 0.071115 | 0.075146 | 0.183424 | 0.915761 | 1 | 538848 |
| k3 | W_ray | 0 | 16 | 283675.400000 | 283739.000000 | 0.022415 | 0.023104 | 0.065217 | 0.964674 | 1 | 538848 |
| k3 | W_ray | 1 | 16 | 31646.400000 | 31807.200000 | 0.505546 | 0.688852 | 0.301630 | 0.866848 | 1 | 538848 |
| k3 | W_cull | pooled | 32 | 3674112.000000 | 3674112.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 538848 |
| k3 | W_cull | 0 | 16 | 1837056.000000 | 1837056.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 538848 |
| k3 | W_cull | 1 | 16 | 1837056.000000 | 1837056.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 538848 |
| k4 | W_ray | pooled | 32 | 392517.800000 | 392901.800000 | 0.097734 | 0.117037 | 0.205556 | 0.914583 | 1 | 539760 |
| k4 | W_ray | 0 | 16 | 335794.000000 | 335878.800000 | 0.025247 | 0.027943 | 0.043056 | 0.961111 | 1 | 539760 |
| k4 | W_ray | 1 | 16 | 56723.800000 | 57023.000000 | 0.524701 | 1.215124 | 0.368056 | 0.868056 | 1 | 539760 |
| k4 | W_cull | pooled | 32 | 7220160.000000 | 7220160.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 539760 |
| k4 | W_cull | 0 | 16 | 3610080.000000 | 3610080.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 539760 |
| k4 | W_cull | 1 | 16 | 3610080.000000 | 3610080.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 539760 |

## Computed outcomes

- **k2 / W_ray**: pooled net gain 0.009010% — NOTHING TO LEARN (below the threshold on every depth level)
- **k2 / W_cull**: pooled net gain 0.000000% — NOTHING TO LEARN (below the threshold on every depth level)
- **k3 / W_ray**: pooled net gain 0.071115% — NOTHING TO LEARN (below the threshold on every depth level)
- **k3 / W_cull**: pooled net gain 0.000000% — NOTHING TO LEARN (below the threshold on every depth level)
- **k4 / W_ray**: pooled net gain 0.097734% — NOTHING TO LEARN (below the threshold on every depth level)
- **k4 / W_cull**: pooled net gain 0.000000% — NOTHING TO LEARN (below the threshold on every depth level)

**Recommendation (workload):** none

> Every (variant, workload) pair is NOTHING TO LEARN. Per-view structure switching has no value on this mesh under either workload with the structures measured here. No model is trained. This is a valid closing result.

## Bucket table

### k2

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

### k3

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

### k4

| slot | label |
|---:|---|
| 0 | bruteforce |
| 1 | flatbvh-sah-leaf4 |
| 2 | flatbvh-sah-leaf8 |
| 3 | flatbvh-sah-leaf16 |
| 4 | pca-oriented |
| 5 | pca-oriented |

