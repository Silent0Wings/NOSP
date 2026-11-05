# nosp_pred_eval (tree) -- seed42_control

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.101837 |
| costRatio (GATE, < 1) | 1.020614 |
| oracleCostRatio | 0.981292 |
| meanEta | -2.370912 |
| medianEta | -1.065072 |
| p10Eta | -3.405946 |
| regressionCount (pred > SAH) | 53 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.185273 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
