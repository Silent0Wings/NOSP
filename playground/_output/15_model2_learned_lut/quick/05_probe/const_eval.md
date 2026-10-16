# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 270 |
| etaPooled (GATE) | -0.633792 |
| costRatio (GATE, < 1) | 1.016034 |
| oracleCostRatio | 0.974702 |
| meanEta | -0.934847 |
| medianEta | 0.000000 |
| p10Eta | -2.343329 |
| regressionCount (pred > SAH) | 131 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 171 |
| population b meanEta | -0.402382 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
