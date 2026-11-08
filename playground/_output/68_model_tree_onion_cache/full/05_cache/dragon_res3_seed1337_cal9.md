# nosp_pred_eval (tree) -- dragon_res3_seed1337_cal9

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.223028 |
| costRatio (GATE, < 1) | 1.007051 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.329423 |
| medianEta | -0.217333 |
| p10Eta | -1.191610 |
| regressionCount (pred > SAH) | 80 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.329423 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
