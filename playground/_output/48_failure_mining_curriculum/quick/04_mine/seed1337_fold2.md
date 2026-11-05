# nosp_pred_eval (tree) -- seed1337_fold2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 4 |
| etaPooled (GATE) | -0.028781 |
| costRatio (GATE, < 1) | 1.001922 |
| oracleCostRatio | 0.933211 |
| meanEta | -0.027325 |
| medianEta | 0.000000 |
| p10Eta | -0.076511 |
| regressionCount (pred > SAH) | 1 |
| degenerateCount | 3 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 4 |
| population b meanEta | -0.027325 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
