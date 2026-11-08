# nosp_pred_eval (root) -- dragon_res3_cap_holdout_seed42_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.515642 |
| costRatio (GATE, < 1) | 0.989907 |
| oracleCostRatio | 0.980425 |
| meanEta | -0.113222 |
| medianEta | 0.412182 |
| p10Eta | -1.306923 |
| regressionCount (pred > SAH) | 267 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 600 |
| population b meanEta | 0.341083 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
