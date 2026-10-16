# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 21 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 28 |
| etaPooled (GATE) | -1.093709 |
| costRatio (GATE, < 1) | 1.084613 |
| oracleCostRatio | 0.922637 |
| meanEta | -3.917354 |
| medianEta | -1.020917 |
| p10Eta | -3.633391 |
| regressionCount (pred > SAH) | 25 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | -1.300930 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
