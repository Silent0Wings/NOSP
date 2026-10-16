# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 3.150628 |
| costRatio (GATE, < 1) | 1.064514 |
| oracleCostRatio | 1.020476 |
| meanEta | -0.708063 |
| medianEta | 0.000000 |
| p10Eta | -0.638023 |
| regressionCount (pred > SAH) | 100 |
| degenerateCount | 58 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.602285 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
