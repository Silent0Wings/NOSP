# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 566 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -0.777712 |
| costRatio (GATE, < 1) | 1.016660 |
| oracleCostRatio | 0.978579 |
| meanEta | -1.185564 |
| medianEta | -0.766198 |
| p10Eta | -2.401460 |
| regressionCount (pred > SAH) | 561 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -0.768231 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
