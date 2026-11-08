# nosp_pred_eval (tree) -- seed42_train_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 768 |
| etaPooled (GATE) | -1.410643 |
| costRatio (GATE, < 1) | 1.026656 |
| oracleCostRatio | 0.981104 |
| meanEta | -4.480043 |
| medianEta | -1.345283 |
| p10Eta | -3.820689 |
| regressionCount (pred > SAH) | 752 |
| degenerateCount | 19 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 638 |
| population b meanEta | -1.365563 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
