# nosp_pred_eval (tree) -- dragon_res3_seed42_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | 0.127512 |
| costRatio (GATE, < 1) | 0.996168 |
| oracleCostRatio | 0.969950 |
| meanEta | 0.068415 |
| medianEta | 0.160621 |
| p10Eta | -0.490223 |
| regressionCount (pred > SAH) | 90 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 252 |
| population b meanEta | 0.088048 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
