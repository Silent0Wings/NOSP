# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 2.947725 |
| costRatio (GATE, < 1) | 1.060359 |
| oracleCostRatio | 1.020476 |
| meanEta | -0.652955 |
| medianEta | 0.000000 |
| p10Eta | -0.973760 |
| regressionCount (pred > SAH) | 92 |
| degenerateCount | 69 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.843932 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
