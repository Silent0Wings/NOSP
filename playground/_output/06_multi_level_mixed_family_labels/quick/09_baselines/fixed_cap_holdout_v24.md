# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 24 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 28 |
| etaPooled (GATE) | -0.479520 |
| costRatio (GATE, < 1) | 1.037097 |
| oracleCostRatio | 0.922637 |
| meanEta | -2.249480 |
| medianEta | -0.476310 |
| p10Eta | -2.026156 |
| regressionCount (pred > SAH) | 25 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | -0.659222 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
