# nosp_pred_eval (tree) -- dragon_res3_seed1337_cal6

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.224820 |
| costRatio (GATE, < 1) | 1.007108 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.326153 |
| medianEta | -0.186138 |
| p10Eta | -1.204990 |
| regressionCount (pred > SAH) | 76 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.326153 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
