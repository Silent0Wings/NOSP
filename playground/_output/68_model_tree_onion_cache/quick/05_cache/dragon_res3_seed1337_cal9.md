# nosp_pred_eval (tree) -- dragon_res3_seed1337_cal9

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | -0.266332 |
| costRatio (GATE, < 1) | 1.023379 |
| oracleCostRatio | 0.912219 |
| meanEta | -0.416943 |
| medianEta | -0.175241 |
| p10Eta | -1.042969 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -0.416943 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
