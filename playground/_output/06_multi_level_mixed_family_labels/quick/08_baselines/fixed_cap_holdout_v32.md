# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 32 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 28 |
| etaPooled (GATE) | -0.301164 |
| costRatio (GATE, < 1) | 1.023299 |
| oracleCostRatio | 0.922637 |
| meanEta | -1.597948 |
| medianEta | -0.194161 |
| p10Eta | -1.497524 |
| regressionCount (pred > SAH) | 20 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | -0.432623 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
