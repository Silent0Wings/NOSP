# nosp_pred_eval (tree) -- dragon_res3_seed42_cal5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | 0.015634 |
| costRatio (GATE, < 1) | 0.998628 |
| oracleCostRatio | 0.912219 |
| meanEta | -0.089057 |
| medianEta | 0.205788 |
| p10Eta | -0.539040 |
| regressionCount (pred > SAH) | 1 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -0.089057 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
