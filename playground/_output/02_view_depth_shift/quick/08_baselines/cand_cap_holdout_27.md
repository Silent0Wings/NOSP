# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 3.024521 |
| costRatio (GATE, < 1) | 1.061931 |
| oracleCostRatio | 1.020476 |
| meanEta | -0.920768 |
| medianEta | 0.000000 |
| p10Eta | -0.973493 |
| regressionCount (pred > SAH) | 97 |
| degenerateCount | 63 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.651755 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
