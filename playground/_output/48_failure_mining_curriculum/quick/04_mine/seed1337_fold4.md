# nosp_pred_eval (tree) -- seed1337_fold4

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | -0.042363 |
| costRatio (GATE, < 1) | 1.004007 |
| oracleCostRatio | 0.905412 |
| meanEta | -0.042414 |
| medianEta | 0.000000 |
| p10Eta | -0.101793 |
| regressionCount (pred > SAH) | 1 |
| degenerateCount | 2 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -0.042414 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
