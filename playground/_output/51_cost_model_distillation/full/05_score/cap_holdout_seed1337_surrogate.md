# nosp_pred_eval (root) -- cap_holdout_seed1337_surrogate

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.116072 |
| costRatio (GATE, < 1) | 0.998429 |
| oracleCostRatio | 0.986469 |
| meanEta | -0.453812 |
| medianEta | 0.062499 |
| p10Eta | -1.174140 |
| regressionCount (pred > SAH) | 417 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 537 |
| population b meanEta | 0.155244 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
