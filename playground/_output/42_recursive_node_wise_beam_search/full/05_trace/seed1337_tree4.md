# nosp_pred_eval (tree) -- seed1337_tree4

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.951225 |
| costRatio (GATE, < 1) | 1.036504 |
| oracleCostRatio | 0.981292 |
| meanEta | -2.830678 |
| medianEta | -1.885745 |
| p10Eta | -5.496491 |
| regressionCount (pred > SAH) | 60 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -2.033966 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
