# nosp_pred_eval (tree) -- dragon_res3_seed1337_cal5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.222933 |
| costRatio (GATE, < 1) | 1.007048 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.326344 |
| medianEta | -0.174571 |
| p10Eta | -1.204990 |
| regressionCount (pred > SAH) | 75 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.326344 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
