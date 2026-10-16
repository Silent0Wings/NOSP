# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 3.294856 |
| costRatio (GATE, < 1) | 1.067467 |
| oracleCostRatio | 1.020476 |
| meanEta | 0.755883 |
| medianEta | 0.000000 |
| p10Eta | -0.295533 |
| regressionCount (pred > SAH) | 89 |
| degenerateCount | 72 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.389939 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
