# nosp_pred_eval (tree) -- conditioned_bunny_seed1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 240 |
| etaPooled (GATE) | -3.586112 |
| costRatio (GATE, < 1) | 1.069520 |
| oracleCostRatio | 0.980614 |
| meanEta | -5.913021 |
| medianEta | -3.382608 |
| p10Eta | -10.603491 |
| regressionCount (pred > SAH) | 239 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 205 |
| population b meanEta | -3.566506 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
