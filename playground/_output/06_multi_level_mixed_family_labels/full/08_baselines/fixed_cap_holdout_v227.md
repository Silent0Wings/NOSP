# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 227 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -0.533432 |
| costRatio (GATE, < 1) | 1.011427 |
| oracleCostRatio | 0.978579 |
| meanEta | -0.934345 |
| medianEta | -0.577018 |
| p10Eta | -1.855159 |
| regressionCount (pred > SAH) | 495 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -0.560179 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
