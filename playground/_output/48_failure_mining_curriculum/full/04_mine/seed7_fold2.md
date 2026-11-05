# nosp_pred_eval (tree) -- seed7_fold2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 36 |
| etaPooled (GATE) | -0.953744 |
| costRatio (GATE, < 1) | 1.020012 |
| oracleCostRatio | 0.979017 |
| meanEta | -1.285029 |
| medianEta | -0.859426 |
| p10Eta | -2.679931 |
| regressionCount (pred > SAH) | 36 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 30 |
| population b meanEta | -0.949647 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
