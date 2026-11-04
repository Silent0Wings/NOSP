# nosp_pred_eval (root) -- knn-outcome seed=7 (trained on subset, scored on test)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -0.377185 |
| costRatio (GATE, < 1) | 1.007356 |
| oracleCostRatio | 0.980497 |
| meanEta | -3.261705 |
| medianEta | -0.272906 |
| p10Eta | -5.223233 |
| regressionCount (pred > SAH) | 419 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 322 |
| population b meanEta | -0.274511 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
