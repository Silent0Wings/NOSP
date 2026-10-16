# nosp_pred_eval (root) -- interleaved best constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | 8.134674 |
| costRatio (GATE, < 1) | 1.052643 |
| oracleCostRatio | 1.006471 |
| meanEta | -1.742545 |
| medianEta | 0.000000 |
| p10Eta | -2.794751 |
| regressionCount (pred > SAH) | 6 |
| degenerateCount | 17 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 9 |
| population b meanEta | -0.359985 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
