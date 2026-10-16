# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 7 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 28 |
| etaPooled (GATE) | -0.427729 |
| costRatio (GATE, < 1) | 1.033091 |
| oracleCostRatio | 0.922637 |
| meanEta | -2.076330 |
| medianEta | -0.394372 |
| p10Eta | -1.900092 |
| regressionCount (pred > SAH) | 23 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | -0.532898 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
