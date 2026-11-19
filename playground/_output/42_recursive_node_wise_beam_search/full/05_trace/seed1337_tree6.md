# nosp_pred_eval (tree) -- seed1337_tree6

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.447313 |
| costRatio (GATE, < 1) | 1.027077 |
| oracleCostRatio | 0.981292 |
| meanEta | -3.090190 |
| medianEta | -1.350689 |
| p10Eta | -4.863272 |
| regressionCount (pred > SAH) | 57 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.392678 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
