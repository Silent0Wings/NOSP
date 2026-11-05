# nosp_pred_eval (tree) -- seed7_learned

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | 0.030025 |
| costRatio (GATE, < 1) | 0.999438 |
| oracleCostRatio | 0.981292 |
| meanEta | 0.020376 |
| medianEta | 0.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 53 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | 0.024239 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
