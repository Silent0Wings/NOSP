# nosp_pred_eval (tree) -- seed1337_train_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 180 |
| etaPooled (GATE) | -1.644742 |
| costRatio (GATE, < 1) | 1.032254 |
| oracleCostRatio | 0.980389 |
| meanEta | -2.115848 |
| medianEta | -1.740852 |
| p10Eta | -3.828200 |
| regressionCount (pred > SAH) | 177 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 154 |
| population b meanEta | -1.605121 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
