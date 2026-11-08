# nosp_pred_eval (tree) -- bunny_seed7_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -0.628131 |
| costRatio (GATE, < 1) | 1.011975 |
| oracleCostRatio | 0.980935 |
| meanEta | -0.766194 |
| medianEta | -0.532045 |
| p10Eta | -1.680544 |
| regressionCount (pred > SAH) | 217 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 215 |
| population b meanEta | -0.631302 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
