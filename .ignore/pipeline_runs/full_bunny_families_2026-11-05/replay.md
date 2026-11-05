# Runtime replay

model: `C:\Users\Gica\Github_Clones\NOSP-\.ignore\pipeline_runs\full_bunny_families_2026-11-05\model1.onnx`  
gating order: refit gate -> cache -> inference -> stabilizer -> rebuild. Costs: the live tree and SAH on the same rays each frame. Timing columns are wall clock (not compared across runs).

| path | frames | gate open | inferences | inferences/frame | cache hits | hit rate | rebuilds | rebuilds/s | suppressed | mean C/C_SAH | inference ms p50 / p99 | rebuild ms p50 / p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| static | 300 | 1 | 1 | 0.0033 | 0 | 0.000 | 1 | 0.20 | 0 | 1.00729 | 0.044 / 0.044 | 2.151 / 2.151 |
| slow_orbit | 300 | 12 | 12 | 0.0400 | 0 | 0.000 | 7 | 1.40 | 5 | 1.00513 | 0.080 / 0.118 | 1.893 / 1.925 |
| fast_orbit | 300 | 150 | 63 | 0.2100 | 87 | 0.580 | 39 | 7.80 | 111 | 1.00904 | 0.033 / 0.090 | 1.870 / 1.918 |
| jitter | 300 | 1 | 1 | 0.0033 | 0 | 0.000 | 1 | 0.20 | 0 | 0.99936 | 0.066 / 0.066 | 1.872 / 1.872 |
| revisit | 300 | 42 | 22 | 0.0733 | 20 | 0.476 | 12 | 2.40 | 30 | 1.00686 | 0.038 / 0.094 | 1.897 / 1.989 |
| teleport | 300 | 15 | 6 | 0.0200 | 9 | 0.600 | 10 | 2.00 | 5 | 1.02118 | 0.054 / 0.095 | 1.914 / 1.952 |
