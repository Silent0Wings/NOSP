# nosp_pred_eval (root) -- bunny_cap_holdout_seed7_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 972 |
| etaPooled (GATE) | 0.148062 |
| costRatio (GATE, < 1) | 0.997992 |
| oracleCostRatio | 0.986438 |
| meanEta | -0.330126 |
| medianEta | 0.100511 |
| p10Eta | -1.060322 |
| regressionCount (pred > SAH) | 403 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 577 |
| population b meanEta | 0.170727 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
