# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 339 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -0.338438 |
| costRatio (GATE, < 1) | 1.007250 |
| oracleCostRatio | 0.978579 |
| meanEta | -0.754294 |
| medianEta | -0.493351 |
| p10Eta | -1.640136 |
| regressionCount (pred > SAH) | 480 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -0.355264 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
