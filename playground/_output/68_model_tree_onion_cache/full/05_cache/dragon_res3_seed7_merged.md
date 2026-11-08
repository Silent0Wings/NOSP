# nosp_pred_eval (tree) -- dragon_res3_seed7_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -0.211032 |
| costRatio (GATE, < 1) | 1.006341 |
| oracleCostRatio | 0.969950 |
| meanEta | -0.326906 |
| medianEta | -0.172591 |
| p10Eta | -1.123481 |
| regressionCount (pred > SAH) | 169 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 252 |
| population b meanEta | -0.286172 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
