# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 3.340059 |
| costRatio (GATE, < 1) | 1.068392 |
| oracleCostRatio | 1.020476 |
| meanEta | -1.009459 |
| medianEta | 0.000000 |
| p10Eta | -1.770078 |
| regressionCount (pred > SAH) | 120 |
| degenerateCount | 33 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.498974 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
