# nosp_pred_eval (root) -- bunny_cap_holdout_seed42_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 972 |
| etaPooled (GATE) | 0.077996 |
| costRatio (GATE, < 1) | 0.998942 |
| oracleCostRatio | 0.986438 |
| meanEta | -0.243380 |
| medianEta | 0.056084 |
| p10Eta | -1.223571 |
| regressionCount (pred > SAH) | 437 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 577 |
| population b meanEta | 0.010563 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
