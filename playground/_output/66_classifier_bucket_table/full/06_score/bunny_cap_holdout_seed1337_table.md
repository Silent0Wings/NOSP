# nosp_pred_eval (root) -- bunny_cap_holdout_seed1337_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 972 |
| etaPooled (GATE) | 0.318721 |
| costRatio (GATE, < 1) | 0.995678 |
| oracleCostRatio | 0.986438 |
| meanEta | 0.044565 |
| medianEta | 0.239130 |
| p10Eta | -0.547465 |
| regressionCount (pred > SAH) | 305 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 577 |
| population b meanEta | 0.314011 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
