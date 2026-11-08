# nosp_pred_eval (tree) -- bunny_seed1337_cal8

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -1.269178 |
| costRatio (GATE, < 1) | 1.022291 |
| oracleCostRatio | 0.982437 |
| meanEta | -1.916112 |
| medianEta | -1.136751 |
| p10Eta | -3.968853 |
| regressionCount (pred > SAH) | 110 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 91 |
| population b meanEta | -1.121503 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
