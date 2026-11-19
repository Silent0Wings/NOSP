# nosp_pred_eval (tree) -- bunny_seed7_cal2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -1.152810 |
| costRatio (GATE, < 1) | 1.020247 |
| oracleCostRatio | 0.982437 |
| meanEta | -1.825573 |
| medianEta | -1.092387 |
| p10Eta | -3.321913 |
| regressionCount (pred > SAH) | 111 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 91 |
| population b meanEta | -1.017406 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
