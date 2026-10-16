# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 1 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -2.632080 |
| costRatio (GATE, < 1) | 1.056383 |
| oracleCostRatio | 0.978579 |
| meanEta | -4.535242 |
| medianEta | -2.607146 |
| p10Eta | -6.725984 |
| regressionCount (pred > SAH) | 669 |
| degenerateCount | 584 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -2.666709 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
