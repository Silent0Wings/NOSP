# nosp_pred_eval (tree) -- dragon_res3_seed1337_cal7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.221940 |
| costRatio (GATE, < 1) | 1.007017 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.323859 |
| medianEta | -0.201571 |
| p10Eta | -1.204990 |
| regressionCount (pred > SAH) | 78 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.323859 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
