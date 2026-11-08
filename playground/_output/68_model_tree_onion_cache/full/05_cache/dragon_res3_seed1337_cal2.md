# nosp_pred_eval (tree) -- dragon_res3_seed1337_cal2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.205313 |
| costRatio (GATE, < 1) | 1.006491 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.307678 |
| medianEta | -0.181968 |
| p10Eta | -1.169427 |
| regressionCount (pred > SAH) | 75 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.307678 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
