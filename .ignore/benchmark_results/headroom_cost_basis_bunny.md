# Proxy cost vs wall clock (headroom-cost-basis-audit)

**Reportable.**

- source: `.ignore/benchmark_results/bunny_dataset_multidist.nospds`
- rays: 64 x 64, seed 1337, 20 warm-up + 50 timed repeats per pair, median
- proxy basis: Ct = 1, Ci = 1.2, counted kernel on the labeler's forced tree
- wall-clock basis: uncounted kernel, same tree and rays, single thread
- power at start / end: 1 / 1 (1 AC, 0 battery, -1 unknown)
- run time: 59.4 s
- tree counts vs the labeler's scorer: 0 mismatches
- recomputed proxy vs the stored costVector (axis family): 200 of 200 equal

## Correlation per family

| family | pairs | Pearson (proxy vs wall-clock) | Spearman (proxy vs wall-clock) | fitted Ct (wall-clock ns) | fitted Ci (wall-clock ns) | fitted Ci/Ct (wall-clock) | R2 (wall-clock) |
|---|---:|---:|---:|---:|---:|---:|---:|
| axis | 200 | 0.9878 | 0.9855 | 18.5418 | -44.6160 | not usable | 0.9822 |
| view_depth | 200 | 0.9907 | 0.9849 | 16.5100 | -34.5275 | not usable | 0.9868 |
| camera_frame | 200 | 0.9912 | 0.9920 | 15.6833 | -29.2697 | not usable | 0.9844 |
| free_oriented | 200 | 0.9895 | 0.9822 | 14.6394 | -22.2413 | not usable | 0.9802 |
| pca | 200 | 0.9910 | 0.9890 | 15.2856 | -28.0262 | not usable | 0.9845 |
| all families | 1000 | 0.9901 | 0.9881 | 15.6711 | -29.0541 | not usable | 0.9829 |

## Pairs per headroom band (proxy headroom of the view)

| family | headroom <= 0 % | 0 < headroom <= 0.5 % | 0.5 < headroom <= 1 % | 1 < headroom <= 5 % | headroom > 5 % | unlabelled |
|---|---:|---:|---:|---:|---:|---:|
| axis | 40 | 40 | 40 | 40 | 40 | 0 |
| view_depth | 40 | 40 | 40 | 40 | 40 | 0 |
| camera_frame | 40 | 40 | 40 | 40 | 40 | 0 |
| free_oriented | 40 | 40 | 40 | 40 | 40 | 0 |
| pca | 40 | 40 | 40 | 40 | 40 | 0 |
| all families | 200 | 200 | 200 | 200 | 200 | 0 |
