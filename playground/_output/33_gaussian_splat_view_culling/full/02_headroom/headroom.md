# Idea 33 G1 headroom (from the dataset)

Gate: at least one family must satisfy mean_reduction_splats >= 0.25 and mean_reduction_keys >= 0.25: 2/2 pass
**G1: PASS**

Reduction = 1 - cutoff count / frustum-surviving count, mean over views (views with a zero denominator are skipped).

| family | distance shell | density (splats) | views | mean red. splats | mean red. keys |
|---|---|---:|---:|---:|---:|
| grid | 0 | 50000 | 512 | 0.3580 | 0.3470 |
| grid | 1 | 50000 | 512 | 0.3710 | 0.3604 |
| grid | 2 | 50000 | 512 | 0.4279 | 0.4099 |
| scalar | 0 | 50000 | 512 | 0.2272 | 0.2289 |
| scalar | 1 | 50000 | 512 | 0.2713 | 0.2732 |
| scalar | 2 | 50000 | 512 | 0.3474 | 0.3445 |
