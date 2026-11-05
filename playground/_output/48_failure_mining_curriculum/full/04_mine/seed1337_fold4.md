# nosp_pred_eval (tree) -- seed1337_fold4

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 36 |
| etaPooled (GATE) | -0.959836 |
| costRatio (GATE, < 1) | 1.020019 |
| oracleCostRatio | 0.979143 |
| meanEta | -1.426693 |
| medianEta | -0.975095 |
| p10Eta | -2.378406 |
| regressionCount (pred > SAH) | 33 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.985176 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
