# nosp_pred_eval (root) -- bunny_cap_holdout_seed42_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -1.159569 |
| costRatio (GATE, < 1) | 1.033531 |
| oracleCostRatio | 0.971083 |
| meanEta | -1.652355 |
| medianEta | -0.666312 |
| p10Eta | -4.091610 |
| regressionCount (pred > SAH) | 12 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 12 |
| population b meanEta | -0.670894 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
