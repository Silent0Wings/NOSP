# nosp_pred_eval (tree) -- seed1337_tree10

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | -1.107311 |
| costRatio (GATE, < 1) | 1.049725 |
| oracleCostRatio | 0.955094 |
| meanEta | -1.156531 |
| medianEta | -1.545099 |
| p10Eta | -1.578584 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -1.156531 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
