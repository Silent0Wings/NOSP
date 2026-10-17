# Runtime replay

model: `build/retrain_e2e/good.onnx`  
gating order: refit gate -> cache -> inference -> stabilizer -> rebuild. Costs: the live tree and SAH on the same rays each frame. Timing columns are wall clock (not compared across runs).

| path | frames | gate open | inferences | inferences/frame | cache hits | hit rate | rebuilds | rebuilds/s | suppressed | mean C/C_SAH | inference ms p50 / p99 | rebuild ms p50 / p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| slow_orbit | 300 | 12 | 12 | 0.0400 | 0 | 0.000 | 1 | 0.20 | 11 | 1.01499 | 0.076 / 4.475 | 3.028 / 3.028 |
