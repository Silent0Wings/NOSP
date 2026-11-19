# nosp_pred_eval (tree) -- dragon_res3_seed42_cal5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.084826 |
| costRatio (GATE, < 1) | 1.002682 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.189789 |
| medianEta | -0.061307 |
| p10Eta | -1.047444 |
| regressionCount (pred > SAH) | 65 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.189789 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
