# nosp_pred_eval (root) -- cap_holdout_seed42_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.205595 |
| costRatio (GATE, < 1) | 0.997218 |
| oracleCostRatio | 0.986469 |
| meanEta | -0.020432 |
| medianEta | 0.203164 |
| p10Eta | -0.749891 |
| regressionCount (pred > SAH) | 342 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 537 |
| population b meanEta | 0.209982 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
