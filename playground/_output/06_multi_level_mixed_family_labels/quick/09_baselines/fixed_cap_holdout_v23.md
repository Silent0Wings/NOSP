# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 23 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 28 |
| etaPooled (GATE) | -0.398040 |
| costRatio (GATE, < 1) | 1.030794 |
| oracleCostRatio | 0.922637 |
| meanEta | -2.758742 |
| medianEta | -0.330154 |
| p10Eta | -1.869539 |
| regressionCount (pred > SAH) | 22 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | -0.638746 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
