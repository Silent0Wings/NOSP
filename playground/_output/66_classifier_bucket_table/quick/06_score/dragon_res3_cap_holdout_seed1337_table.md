# nosp_pred_eval (root) -- dragon_res3_cap_holdout_seed1337_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.257614 |
| costRatio (GATE, < 1) | 1.007372 |
| oracleCostRatio | 0.971385 |
| meanEta | -0.106195 |
| medianEta | 0.020833 |
| p10Eta | -1.180965 |
| regressionCount (pred > SAH) | 8 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -0.260767 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
