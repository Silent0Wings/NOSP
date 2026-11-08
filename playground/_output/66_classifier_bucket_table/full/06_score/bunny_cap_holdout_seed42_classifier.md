# nosp_pred_eval (root) -- bunny_cap_holdout_seed42_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 972 |
| etaPooled (GATE) | 0.167605 |
| costRatio (GATE, < 1) | 0.997727 |
| oracleCostRatio | 0.986438 |
| meanEta | -0.111127 |
| medianEta | 0.172316 |
| p10Eta | -0.811407 |
| regressionCount (pred > SAH) | 358 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 577 |
| population b meanEta | 0.234909 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
