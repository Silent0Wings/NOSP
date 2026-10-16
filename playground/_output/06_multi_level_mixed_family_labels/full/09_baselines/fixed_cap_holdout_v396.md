# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 396 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -2.168482 |
| costRatio (GATE, < 1) | 1.046452 |
| oracleCostRatio | 0.978579 |
| meanEta | -3.407207 |
| medianEta | -1.999782 |
| p10Eta | -6.071897 |
| regressionCount (pred > SAH) | 668 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -2.205147 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
