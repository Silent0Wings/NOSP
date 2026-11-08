# nosp_pred_eval (root) -- dragon_res3_cap_holdout_seed42_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -1.329506 |
| costRatio (GATE, < 1) | 1.038044 |
| oracleCostRatio | 0.971385 |
| meanEta | -1.136608 |
| medianEta | -0.537163 |
| p10Eta | -4.180305 |
| regressionCount (pred > SAH) | 13 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -1.430596 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
