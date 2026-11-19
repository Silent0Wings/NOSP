# nosp_pred_eval (tree) -- seed42_train_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 180 |
| etaPooled (GATE) | -1.333765 |
| costRatio (GATE, < 1) | 1.026156 |
| oracleCostRatio | 0.980389 |
| meanEta | -1.879028 |
| medianEta | -1.264600 |
| p10Eta | -3.221799 |
| regressionCount (pred > SAH) | 176 |
| degenerateCount | 6 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 154 |
| population b meanEta | -1.287765 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
