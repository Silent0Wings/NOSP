# nosp_pred_eval (tree) -- bunny_seed7_model

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.110949 |
| costRatio (GATE, < 1) | 1.008115 |
| oracleCostRatio | 0.926855 |
| meanEta | -0.300507 |
| medianEta | -0.176964 |
| p10Eta | -0.890594 |
| regressionCount (pred > SAH) | 5 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.300507 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
