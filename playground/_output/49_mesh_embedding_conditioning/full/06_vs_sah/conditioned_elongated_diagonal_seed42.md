# nosp_pred_eval (tree) -- conditioned_elongated_diagonal_seed42

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 240 |
| etaPooled (GATE) | -13.269262 |
| costRatio (GATE, < 1) | 1.198417 |
| oracleCostRatio | 0.985047 |
| meanEta | -102.778298 |
| medianEta | -6.167838 |
| p10Eta | -98.484590 |
| regressionCount (pred > SAH) | 239 |
| degenerateCount | 33 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 102 |
| population b meanEta | -8.718697 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
