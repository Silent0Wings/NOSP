# Runtime replay

model: `C:\Users\Gica\Github_Clones\NOSP-\.ignore\pipeline_runs\full_bunny_forced_2026-11-05\model1.onnx`  
gating order: refit gate -> cache -> inference -> stabilizer -> rebuild. Costs: the live tree and SAH on the same rays each frame. Timing columns are wall clock (not compared across runs).

| path | frames | gate open | inferences | inferences/frame | cache hits | hit rate | rebuilds | rebuilds/s | suppressed | mean C/C_SAH | inference ms p50 / p99 | rebuild ms p50 / p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| static | 300 | 1 | 1 | 0.0033 | 0 | 0.000 | 1 | 0.20 | 0 | 1.00729 | 0.049 / 0.049 | 2.227 / 2.227 |
| slow_orbit | 300 | 12 | 12 | 0.0400 | 0 | 0.000 | 7 | 1.40 | 5 | 1.00513 | 0.097 / 0.128 | 1.963 / 2.041 |
| fast_orbit | 300 | 150 | 63 | 0.2100 | 87 | 0.580 | 39 | 7.80 | 111 | 1.00904 | 0.034 / 0.119 | 1.892 / 2.089 |
| jitter | 300 | 1 | 1 | 0.0033 | 0 | 0.000 | 1 | 0.20 | 0 | 0.99936 | 0.076 / 0.076 | 1.893 / 1.893 |
| revisit | 300 | 42 | 22 | 0.0733 | 20 | 0.476 | 12 | 2.40 | 30 | 1.00686 | 0.075 / 0.146 | 1.880 / 1.980 |
| teleport | 300 | 15 | 6 | 0.0200 | 9 | 0.600 | 10 | 2.00 | 5 | 1.02118 | 0.081 / 0.123 | 1.906 / 2.033 |
