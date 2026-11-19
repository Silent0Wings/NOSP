# nosp_pred_eval (tree) -- seed42_fold1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 36 |
| etaPooled (GATE) | -1.017335 |
| costRatio (GATE, < 1) | 1.020290 |
| oracleCostRatio | 0.980056 |
| meanEta | -1.267437 |
| medianEta | -0.996436 |
| p10Eta | -2.903201 |
| regressionCount (pred > SAH) | 32 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 32 |
| population b meanEta | -0.945515 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
