# nosp_pred_eval (tree) -- seed42

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 40 |
| etaPooled (GATE) | -1.225465 |
| costRatio (GATE, < 1) | 1.023130 |
| oracleCostRatio | 0.981125 |
| meanEta | -3.035146 |
| medianEta | -1.258426 |
| p10Eta | -4.820464 |
| regressionCount (pred > SAH) | 36 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 34 |
| population b meanEta | -1.256958 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
