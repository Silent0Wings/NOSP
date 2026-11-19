# nosp_pred_eval (tree) -- bunny_seed7_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -0.995084 |
| costRatio (GATE, < 1) | 1.018971 |
| oracleCostRatio | 0.980935 |
| meanEta | -1.173085 |
| medianEta | -0.928552 |
| p10Eta | -2.600938 |
| regressionCount (pred > SAH) | 243 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 215 |
| population b meanEta | -1.032585 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
