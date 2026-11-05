# nosp_pred_eval (tree) -- seed1337_tree7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | -1.025943 |
| costRatio (GATE, < 1) | 1.046071 |
| oracleCostRatio | 0.955094 |
| meanEta | -1.070915 |
| medianEta | -0.898550 |
| p10Eta | -1.619711 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -1.070915 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
