# nosp_pred_eval (root) -- random seed=1337 (trained on subset, scored on test)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -0.489809 |
| costRatio (GATE, < 1) | 1.009553 |
| oracleCostRatio | 0.980497 |
| meanEta | -3.556861 |
| medianEta | -0.272097 |
| p10Eta | -5.313472 |
| regressionCount (pred > SAH) | 418 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 322 |
| population b meanEta | -0.249588 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
