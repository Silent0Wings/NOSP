# nosp_pred_eval (root) -- grid_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | -0.090355 |
| costRatio (GATE, < 1) | 1.002600 |
| oracleCostRatio | 0.971229 |
| meanEta | -0.074702 |
| medianEta | 0.165142 |
| p10Eta | -0.778008 |
| regressionCount (pred > SAH) | 9 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 19 |
| population b meanEta | -0.114361 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
