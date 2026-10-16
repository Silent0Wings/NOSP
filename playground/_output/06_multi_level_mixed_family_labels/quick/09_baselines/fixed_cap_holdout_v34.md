# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 34 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 28 |
| etaPooled (GATE) | -0.710108 |
| costRatio (GATE, < 1) | 1.054936 |
| oracleCostRatio | 0.922637 |
| meanEta | -3.149408 |
| medianEta | -0.713997 |
| p10Eta | -2.984407 |
| regressionCount (pred > SAH) | 26 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | -0.946661 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
