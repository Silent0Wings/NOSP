# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 113 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -0.247672 |
| costRatio (GATE, < 1) | 1.005305 |
| oracleCostRatio | 0.978579 |
| meanEta | -0.618713 |
| medianEta | -0.167274 |
| p10Eta | -1.764983 |
| regressionCount (pred > SAH) | 409 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -0.239456 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
