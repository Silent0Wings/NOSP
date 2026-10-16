# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 27 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 28 |
| etaPooled (GATE) | -0.438191 |
| costRatio (GATE, < 1) | 1.033900 |
| oracleCostRatio | 0.922637 |
| meanEta | -1.981754 |
| medianEta | -0.459507 |
| p10Eta | -2.397617 |
| regressionCount (pred > SAH) | 22 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | -0.636204 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
