# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 283 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -0.838623 |
| costRatio (GATE, < 1) | 1.017965 |
| oracleCostRatio | 0.978579 |
| meanEta | -1.588615 |
| medianEta | -0.750968 |
| p10Eta | -2.986607 |
| regressionCount (pred > SAH) | 503 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -0.828437 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
