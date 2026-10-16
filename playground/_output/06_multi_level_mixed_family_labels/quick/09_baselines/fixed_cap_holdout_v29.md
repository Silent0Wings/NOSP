# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 29 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 28 |
| etaPooled (GATE) | -0.489244 |
| costRatio (GATE, < 1) | 1.037850 |
| oracleCostRatio | 0.922637 |
| meanEta | -2.394554 |
| medianEta | -0.358274 |
| p10Eta | -1.804372 |
| regressionCount (pred > SAH) | 23 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | -0.566619 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
