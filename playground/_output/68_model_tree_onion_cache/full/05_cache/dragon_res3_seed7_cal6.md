# nosp_pred_eval (tree) -- dragon_res3_seed7_cal6

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.140329 |
| costRatio (GATE, < 1) | 1.004437 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.203394 |
| medianEta | -0.107914 |
| p10Eta | -0.803304 |
| regressionCount (pred > SAH) | 67 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.203394 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
