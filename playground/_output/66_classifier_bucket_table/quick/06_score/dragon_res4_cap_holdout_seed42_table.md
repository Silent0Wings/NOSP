# nosp_pred_eval (root) -- dragon_res4_cap_holdout_seed42_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -1.217968 |
| costRatio (GATE, < 1) | 1.046627 |
| oracleCostRatio | 0.961717 |
| meanEta | -1.661677 |
| medianEta | -1.051088 |
| p10Eta | -4.028385 |
| regressionCount (pred > SAH) | 16 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 14 |
| population b meanEta | -1.762817 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
