# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 2.711947 |
| costRatio (GATE, < 1) | 1.055531 |
| oracleCostRatio | 1.020476 |
| meanEta | -0.870574 |
| medianEta | 0.000000 |
| p10Eta | -0.068010 |
| regressionCount (pred > SAH) | 70 |
| degenerateCount | 97 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.630936 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
