# nosp_pred_eval (tree) -- bunny_seed42_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -1.054487 |
| costRatio (GATE, < 1) | 1.020103 |
| oracleCostRatio | 0.980935 |
| meanEta | -1.656085 |
| medianEta | -1.053539 |
| p10Eta | -2.594182 |
| regressionCount (pred > SAH) | 238 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 215 |
| population b meanEta | -1.082951 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
