# nosp_pred_eval (tree) -- bunny_seed1337_model

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -1.077717 |
| costRatio (GATE, < 1) | 1.020546 |
| oracleCostRatio | 0.980935 |
| meanEta | -1.939718 |
| medianEta | -1.011932 |
| p10Eta | -2.687263 |
| regressionCount (pred > SAH) | 244 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 215 |
| population b meanEta | -1.113274 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
