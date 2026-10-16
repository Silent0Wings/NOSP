# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 3.496750 |
| costRatio (GATE, < 1) | 1.071601 |
| oracleCostRatio | 1.020476 |
| meanEta | -0.578198 |
| medianEta | 0.000000 |
| p10Eta | -1.391804 |
| regressionCount (pred > SAH) | 94 |
| degenerateCount | 68 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.641157 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
