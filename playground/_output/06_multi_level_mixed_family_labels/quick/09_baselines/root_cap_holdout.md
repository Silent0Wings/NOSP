# nosp_pred_eval (tree) -- cap_holdout label root only

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 5 |
| etaPooled (GATE) | 0.668306 |
| costRatio (GATE, < 1) | 0.944195 |
| oracleCostRatio | 0.916498 |
| meanEta | 0.667207 |
| medianEta | 0.668852 |
| p10Eta | 0.510919 |
| regressionCount (pred > SAH) | 0 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 5 |
| population b meanEta | 0.667207 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
