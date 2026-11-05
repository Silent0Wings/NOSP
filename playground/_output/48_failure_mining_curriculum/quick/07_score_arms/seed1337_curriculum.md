# nosp_pred_eval (tree) -- seed1337_curriculum

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.085648 |
| costRatio (GATE, < 1) | 1.006907 |
| oracleCostRatio | 0.919351 |
| meanEta | -0.149303 |
| medianEta | -0.019927 |
| p10Eta | -0.427982 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 3 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.149303 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
