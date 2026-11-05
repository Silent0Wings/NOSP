# nosp_pred_eval (root) -- cap_holdout_seed7_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.187491 |
| costRatio (GATE, < 1) | 0.997463 |
| oracleCostRatio | 0.986469 |
| meanEta | 0.018067 |
| medianEta | 0.169887 |
| p10Eta | -0.769892 |
| regressionCount (pred > SAH) | 338 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 537 |
| population b meanEta | 0.192436 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
