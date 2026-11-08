# nosp_pred_eval (tree) -- dragon_res4_seed1337_cal8

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | -0.141176 |
| costRatio (GATE, < 1) | 1.012244 |
| oracleCostRatio | 0.913275 |
| meanEta | -0.313297 |
| medianEta | -0.556885 |
| p10Eta | -0.604146 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -0.313297 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
