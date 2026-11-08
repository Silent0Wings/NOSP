# nosp_pred_eval (tree) -- bunny_seed7_model

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -1.023976 |
| costRatio (GATE, < 1) | 1.019522 |
| oracleCostRatio | 0.980935 |
| meanEta | -1.180311 |
| medianEta | -0.940165 |
| p10Eta | -2.674713 |
| regressionCount (pred > SAH) | 239 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 215 |
| population b meanEta | -1.059555 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
