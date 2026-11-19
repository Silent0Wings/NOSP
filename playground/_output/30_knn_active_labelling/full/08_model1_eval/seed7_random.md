# nosp_pred_eval (root) -- random seed=7 (trained on subset, scored on test)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -0.587439 |
| costRatio (GATE, < 1) | 1.011457 |
| oracleCostRatio | 0.980497 |
| meanEta | -2.876405 |
| medianEta | -0.414322 |
| p10Eta | -5.787933 |
| regressionCount (pred > SAH) | 433 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 322 |
| population b meanEta | -0.367961 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
