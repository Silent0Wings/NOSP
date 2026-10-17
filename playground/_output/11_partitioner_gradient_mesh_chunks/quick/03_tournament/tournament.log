# Gate 1 — partitioner-gradient tournament

Net gain = `1 - C_oracle(variant, overhead included) / C_globalBest`. Gross gain = the same with layout overhead excluded (diagnostic). `globalBestSlot` is the single structure with the lowest total cost over the whole dataset, per workload — the status quo every variant must beat.


| variant | workload | depth | poses | oracle cost | global-best cost | net gain % | gross gain % | view-dep index | flat share | global-best slot | memory (B) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| k2 | W_ray | pooled | 32 | 209626.000000 | 209702.400000 | 0.036433 | 0.052994 | 0.187500 | 0.839844 | 1 | 538276 |
| k2 | W_ray | 0 | 16 | 166081.800000 | 166117.400000 | 0.021431 | 0.026697 | 0.101562 | 0.914062 | 1 | 538276 |
| k2 | W_ray | 1 | 16 | 43544.200000 | 43585.000000 | 0.093610 | 0.377184 | 0.273438 | 0.765625 | 1 | 538276 |
| k2 | W_cull | pooled | 32 | 1272320.000000 | 1272320.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 538276 |
| k2 | W_cull | 0 | 16 | 636160.000000 | 636160.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 538276 |
| k2 | W_cull | 1 | 16 | 636160.000000 | 636160.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 538276 |
| k3 | W_ray | pooled | 32 | 333731.800000 | 333958.600000 | 0.067913 | 0.155831 | 0.415761 | 0.626359 | 1 | 538848 |
| k3 | W_ray | 0 | 16 | 229162.200000 | 229226.600000 | 0.028094 | 0.047697 | 0.269022 | 0.769022 | 1 | 538848 |
| k3 | W_ray | 1 | 16 | 104569.600000 | 104732.000000 | 0.155062 | 1.543139 | 0.562500 | 0.483696 | 1 | 538848 |
| k3 | W_cull | pooled | 32 | 3657920.000000 | 3657920.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 538848 |
| k3 | W_cull | 0 | 16 | 1828960.000000 | 1828960.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 538848 |
| k3 | W_cull | 1 | 16 | 1828960.000000 | 1828960.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 538848 |
| k4 | W_ray | pooled | 32 | 529209.800000 | 529596.200000 | 0.072961 | 0.240065 | 0.512500 | 0.506944 | 1 | 539760 |
| k4 | W_ray | 0 | 16 | 333307.600000 | 333472.000000 | 0.049299 | 0.110223 | 0.334722 | 0.681944 | 1 | 539760 |
| k4 | W_ray | 1 | 16 | 195902.200000 | 196124.200000 | 0.113194 | 1.880687 | 0.690278 | 0.331944 | 1 | 539760 |
| k4 | W_cull | pooled | 32 | 7156800.000000 | 7156800.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 539760 |
| k4 | W_cull | 0 | 16 | 3578400.000000 | 3578400.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 539760 |
| k4 | W_cull | 1 | 16 | 3578400.000000 | 3578400.000000 | 0.000000 | 0.000000 | 0.000000 | 1.000000 | 0 | 539760 |

## Computed outcomes

- **k2 / W_ray**: pooled net gain 0.036433% — NOTHING TO LEARN (below the threshold on every depth level)
- **k2 / W_cull**: pooled net gain 0.000000% — NOTHING TO LEARN (below the threshold on every depth level)
- **k3 / W_ray**: pooled net gain 0.067913% — NOTHING TO LEARN (below the threshold on every depth level)
- **k3 / W_cull**: pooled net gain 0.000000% — NOTHING TO LEARN (below the threshold on every depth level)
- **k4 / W_ray**: pooled net gain 0.072961% — NOTHING TO LEARN (below the threshold on every depth level)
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

