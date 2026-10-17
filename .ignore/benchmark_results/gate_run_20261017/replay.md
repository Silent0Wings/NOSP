# Runtime replay

model: `build/retrain_e2e/good.onnx`  
gating order: refit gate -> cache -> inference -> stabilizer -> rebuild. Costs: the live tree and SAH on the same rays each frame. Timing columns are wall clock (not compared across runs).

| path | frames | gate open | inferences | inferences/frame | cache hits | hit rate | rebuilds | rebuilds/s | suppressed | mean C/C_SAH | inference ms p50 / p99 | rebuild ms p50 / p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| slow_orbit | 4000 | 154 | 122 | 0.0305 | 32 | 0.208 | 14 | 0.21 | 140 | 1.02506 | 0.047 / 0.135 | 1.516 / 1.544 |
