# nosp_pred_eval (tree) -- seed1337_fold1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 36 |
| etaPooled (GATE) | -1.162185 |
| costRatio (GATE, < 1) | 1.024648 |
| oracleCostRatio | 0.978792 |
| meanEta | -1.291734 |
| medianEta | -1.210894 |
| p10Eta | -2.200094 |
| regressionCount (pred > SAH) | 34 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 32 |
| population b meanEta | -1.244383 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
