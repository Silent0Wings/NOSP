# nosp_pred_eval (root) -- cap_holdout_constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.027159 |
| costRatio (GATE, < 1) | 0.999633 |
| oracleCostRatio | 0.986469 |
| meanEta | -0.018897 |
| medianEta | 0.000000 |
| p10Eta | -0.318352 |
| regressionCount (pred > SAH) | 467 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 537 |
| population b meanEta | -0.017612 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
