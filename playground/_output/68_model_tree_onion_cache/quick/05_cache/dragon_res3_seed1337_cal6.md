# nosp_pred_eval (tree) -- dragon_res3_seed1337_cal6

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | -0.174204 |
| costRatio (GATE, < 1) | 1.015292 |
| oracleCostRatio | 0.912219 |
| meanEta | -0.345047 |
| medianEta | -0.175241 |
| p10Eta | -1.042969 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -0.345047 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
