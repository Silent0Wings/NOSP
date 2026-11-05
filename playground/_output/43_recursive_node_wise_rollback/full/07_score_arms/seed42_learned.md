# nosp_pred_eval (tree) -- seed42_learned

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | 0.021947 |
| costRatio (GATE, < 1) | 0.999589 |
| oracleCostRatio | 0.981292 |
| meanEta | 0.046259 |
| medianEta | 0.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 54 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | 0.020442 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
