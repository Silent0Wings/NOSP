# nosp_pred_eval (tree) -- seed7_train_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 180 |
| etaPooled (GATE) | -1.474587 |
| costRatio (GATE, < 1) | 1.028917 |
| oracleCostRatio | 0.980389 |
| meanEta | -2.119902 |
| medianEta | -1.367702 |
| p10Eta | -3.891346 |
| regressionCount (pred > SAH) | 175 |
| degenerateCount | 5 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 154 |
| population b meanEta | -1.430547 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
