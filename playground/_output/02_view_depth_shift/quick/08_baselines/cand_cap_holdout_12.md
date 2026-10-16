# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 3.345044 |
| costRatio (GATE, < 1) | 1.068495 |
| oracleCostRatio | 1.020476 |
| meanEta | -3.563728 |
| medianEta | 0.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 72 |
| degenerateCount | 89 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.288343 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
