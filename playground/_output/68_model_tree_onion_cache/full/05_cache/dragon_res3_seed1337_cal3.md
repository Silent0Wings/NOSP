# nosp_pred_eval (tree) -- dragon_res3_seed1337_cal3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.203814 |
| costRatio (GATE, < 1) | 1.006444 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.303693 |
| medianEta | -0.174571 |
| p10Eta | -1.169427 |
| regressionCount (pred > SAH) | 75 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.303693 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
