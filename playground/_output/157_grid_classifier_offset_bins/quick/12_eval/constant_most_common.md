# nosp_pred_eval (root) -- constant_most_common

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | -0.105850 |
| costRatio (GATE, < 1) | 1.003045 |
| oracleCostRatio | 0.971229 |
| meanEta | 0.048312 |
| medianEta | 0.120423 |
| p10Eta | -0.752675 |
| regressionCount (pred > SAH) | 9 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 19 |
| population b meanEta | -0.056868 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
