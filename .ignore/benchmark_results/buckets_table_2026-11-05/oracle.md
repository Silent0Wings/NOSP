# Runtime replay

model: `(oracle, gate every-frame)`  
gating order: refit gate -> cache -> inference -> stabilizer -> rebuild. Costs: the live tree and SAH on the same rays each frame. Timing columns are wall clock (not compared across runs).

| path | frames | gate open | inferences | inferences/frame | cache hits | hit rate | rebuilds | rebuilds/s | suppressed | mean C/C_SAH | inference ms p50 / p99 | rebuild ms p50 / p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| static | 300 | 300 | 300 | 1.0000 | 0 | 0.000 | 1 | 0.20 | 0 | 0.97941 | 56.545 / 59.925 | 1.922 / 1.922 |
| slow_orbit | 300 | 300 | 300 | 1.0000 | 0 | 0.000 | 86 | 17.20 | 0 | 0.98800 | 58.266 / 61.029 | 1.842 / 2.287 |
| fast_orbit | 300 | 300 | 300 | 1.0000 | 0 | 0.000 | 213 | 42.60 | 0 | 0.98765 | 58.055 / 63.052 | 1.850 / 2.305 |
| jitter | 300 | 300 | 300 | 1.0000 | 0 | 0.000 | 1 | 0.20 | 0 | 0.97779 | 56.751 / 60.752 | 1.829 / 1.829 |
| revisit | 300 | 300 | 300 | 1.0000 | 0 | 0.000 | 151 | 30.20 | 0 | 0.98906 | 58.865 / 62.747 | 1.843 / 1.966 |
| teleport | 300 | 300 | 300 | 1.0000 | 0 | 0.000 | 12 | 2.40 | 0 | 0.97579 | 57.458 / 62.595 | 1.883 / 2.692 |

## Oracle refit-gate path test

gate every-frame: re-infer on every frame  
Predictor = the labeler (no ONNX): when the gate fires, the held plane becomes that frame's oracle winner; otherwise the previous plane is held. rho = (C_SAH - C_held) / (C_SAH - C_opt) of the held plane against the same frame's oracle optimum; a frame passes at rho >= 0.97 (flat frames: C_held <= C_opt (1 + 0.005)). Costs are the probe's (ray grid of --rays, jitter seed 0). Radius-map `fallbacks` count decisions taken with the fixed thresholds because the pose was outside the sampled band.

| path | frames | inferences | inferences/frame | plane switches | frames passing | pass rate | flat frames | min rho | gate fallbacks | mean C/C_SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| static | 300 | 300 | 1.0000 | 1 | 300 | 1.0000 | 0 | 1 | 0 | 0.97941 |
| slow_orbit | 300 | 300 | 1.0000 | 86 | 300 | 1.0000 | 67 | 1 | 0 | 0.98800 |
| fast_orbit | 300 | 300 | 1.0000 | 213 | 300 | 1.0000 | 81 | 1 | 0 | 0.98765 |
| jitter | 300 | 300 | 1.0000 | 1 | 300 | 1.0000 | 0 | 1 | 0 | 0.97779 |
| revisit | 300 | 300 | 1.0000 | 151 | 300 | 1.0000 | 84 | 1 | 0 | 0.98906 |
| teleport | 300 | 300 | 1.0000 | 12 | 300 | 1.0000 | 0 | 1 | 0 | 0.97579 |
