# nosp_pred_eval (tree) -- seed7_train_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 180 |
| etaPooled (GATE) | -1.219951 |
| costRatio (GATE, < 1) | 1.023924 |
| oracleCostRatio | 0.980389 |
| meanEta | -1.679363 |
| medianEta | -1.265464 |
| p10Eta | -3.373650 |
| regressionCount (pred > SAH) | 178 |
| degenerateCount | 4 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 154 |
| population b meanEta | -1.174182 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
