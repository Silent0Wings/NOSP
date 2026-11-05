# nosp_pred_eval (tree) -- seed1337_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.609136 |
| costRatio (GATE, < 1) | 1.030104 |
| oracleCostRatio | 0.981292 |
| meanEta | -3.191787 |
| medianEta | -1.500958 |
| p10Eta | -7.633491 |
| regressionCount (pred > SAH) | 58 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.523812 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
