# nosp_pred_eval (tree) -- bunny_seed42_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -0.645539 |
| costRatio (GATE, < 1) | 1.012307 |
| oracleCostRatio | 0.980935 |
| meanEta | -1.024585 |
| medianEta | -0.611374 |
| p10Eta | -1.834076 |
| regressionCount (pred > SAH) | 220 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 215 |
| population b meanEta | -0.638908 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
