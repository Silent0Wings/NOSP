# nosp_pred_eval (tree) -- seed1337_learned

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.054563 |
| costRatio (GATE, < 1) | 1.004400 |
| oracleCostRatio | 0.919351 |
| meanEta | -0.092459 |
| medianEta | 0.000000 |
| p10Eta | -0.304827 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 3 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.092459 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
