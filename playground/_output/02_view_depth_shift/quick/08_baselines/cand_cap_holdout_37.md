# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 2.479134 |
| costRatio (GATE, < 1) | 1.050764 |
| oracleCostRatio | 1.020476 |
| meanEta | -0.948836 |
| medianEta | 0.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 59 |
| degenerateCount | 108 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.539282 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
