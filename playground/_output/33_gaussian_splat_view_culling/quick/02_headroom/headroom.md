# Idea 33 G1 headroom (from the dataset)

Gate: at least one family must satisfy mean_reduction_splats >= 0.25 and mean_reduction_keys >= 0.25: 1/2 pass
**G1: PASS**

Reduction = 1 - cutoff count / frustum-surviving count, mean over views (views with a zero denominator are skipped).

| family | distance shell | density (splats) | views | mean red. splats | mean red. keys |
|---|---|---:|---:|---:|---:|
| grid | 0 | 4999 | 16 | 0.2949 | 0.2603 |
| scalar | 0 | 4999 | 16 | 0.1601 | 0.1566 |
