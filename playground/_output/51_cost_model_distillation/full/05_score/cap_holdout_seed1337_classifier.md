# nosp_pred_eval (root) -- cap_holdout_seed1337_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.183366 |
| costRatio (GATE, < 1) | 0.997519 |
| oracleCostRatio | 0.986469 |
| meanEta | -0.037297 |
| medianEta | 0.159759 |
| p10Eta | -0.880318 |
| regressionCount (pred > SAH) | 342 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 537 |
| population b meanEta | 0.197056 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
