# nosp_pred_eval (tree) -- dragon_res3_seed1337_cal8

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.222898 |
| costRatio (GATE, < 1) | 1.007047 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.329208 |
| medianEta | -0.204349 |
| p10Eta | -1.290574 |
| regressionCount (pred > SAH) | 79 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.329208 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
