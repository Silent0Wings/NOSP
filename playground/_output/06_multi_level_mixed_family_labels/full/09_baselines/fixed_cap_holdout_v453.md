# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 453 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -1.040035 |
| costRatio (GATE, < 1) | 1.022279 |
| oracleCostRatio | 0.978579 |
| meanEta | -1.926608 |
| medianEta | -1.207307 |
| p10Eta | -3.594307 |
| regressionCount (pred > SAH) | 524 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -1.032326 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
