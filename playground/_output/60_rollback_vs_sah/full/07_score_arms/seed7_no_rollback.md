# nosp_pred_eval (tree) -- seed7_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -1.239196 |
| costRatio (GATE, < 1) | 1.023625 |
| oracleCostRatio | 0.980935 |
| meanEta | -1.922822 |
| medianEta | -1.137059 |
| p10Eta | -3.039446 |
| regressionCount (pred > SAH) | 247 |
| degenerateCount | 5 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 215 |
| population b meanEta | -1.273859 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
