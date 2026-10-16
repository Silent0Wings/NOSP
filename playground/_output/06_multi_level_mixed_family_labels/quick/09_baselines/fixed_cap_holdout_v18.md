# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 18 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 28 |
| etaPooled (GATE) | -0.451451 |
| costRatio (GATE, < 1) | 1.034926 |
| oracleCostRatio | 0.922637 |
| meanEta | -2.644496 |
| medianEta | -0.487114 |
| p10Eta | -1.463298 |
| regressionCount (pred > SAH) | 23 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | -0.568880 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
