# nosp_pred_eval (tree) -- seed42_curriculum

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.101287 |
| costRatio (GATE, < 1) | 1.020603 |
| oracleCostRatio | 0.981292 |
| meanEta | -2.287017 |
| medianEta | -1.140336 |
| p10Eta | -4.656330 |
| regressionCount (pred > SAH) | 54 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.210472 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
