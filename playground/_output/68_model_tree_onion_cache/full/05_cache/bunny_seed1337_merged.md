# nosp_pred_eval (tree) -- bunny_seed1337_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -1.098166 |
| costRatio (GATE, < 1) | 1.020936 |
| oracleCostRatio | 0.980935 |
| meanEta | -1.767629 |
| medianEta | -1.012532 |
| p10Eta | -2.858581 |
| regressionCount (pred > SAH) | 246 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 215 |
| population b meanEta | -1.125713 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
