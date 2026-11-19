# nosp_pred_eval (root) -- dragon_res4_cap_holdout_seed42_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -1.553302 |
| costRatio (GATE, < 1) | 1.059464 |
| oracleCostRatio | 0.961717 |
| meanEta | -1.674252 |
| medianEta | -0.939777 |
| p10Eta | -5.036033 |
| regressionCount (pred > SAH) | 12 |
| degenerateCount | 2 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 14 |
| population b meanEta | -1.850414 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
