# Runtime replay

model: `(baseline SAH only)`  
gating order: refit gate -> cache -> inference -> stabilizer -> rebuild. Costs: the live tree and SAH on the same rays each frame. Timing columns are wall clock (not compared across runs).

| path | frames | gate open | inferences | inferences/frame | cache hits | hit rate | rebuilds | rebuilds/s | suppressed | mean C/C_SAH | inference ms p50 / p99 | rebuild ms p50 / p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| static | 300 | 1 | 0 | 0.0000 | 0 | 0.000 | 1 | 0.20 | 0 | 1.00000 | 0.000 / 0.000 | 2.095 / 2.095 |
| slow_orbit | 300 | 12 | 0 | 0.0000 | 0 | 0.000 | 12 | 2.40 | 0 | 1.00000 | 0.000 / 0.000 | 1.758 / 1.798 |
| fast_orbit | 300 | 150 | 0 | 0.0000 | 0 | 0.000 | 150 | 30.00 | 0 | 1.00000 | 0.000 / 0.000 | 1.833 / 1.938 |
| jitter | 300 | 1 | 0 | 0.0000 | 0 | 0.000 | 1 | 0.20 | 0 | 1.00000 | 0.000 / 0.000 | 1.793 / 1.793 |
| revisit | 300 | 42 | 0 | 0.0000 | 0 | 0.000 | 42 | 8.40 | 0 | 1.00000 | 0.000 / 0.000 | 1.819 / 2.385 |
| teleport | 300 | 15 | 0 | 0.0000 | 0 | 0.000 | 15 | 3.00 | 0 | 1.00000 | 0.000 / 0.000 | 1.865 / 1.889 |
