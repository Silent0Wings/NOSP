# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 360 |
| etaPooled (GATE) | -0.661596 |
| costRatio (GATE, < 1) | 1.013341 |
| oracleCostRatio | 0.979836 |
| meanEta | -2.376954 |
| medianEta | -0.042435 |
| p10Eta | -3.678862 |
| regressionCount (pred > SAH) | 209 |
| degenerateCount | 2 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 196 |
| population b meanEta | -0.026793 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
