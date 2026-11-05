# nosp_pred_eval (tree) -- seed1337_tree3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.225727 |
| costRatio (GATE, < 1) | 1.022931 |
| oracleCostRatio | 0.981292 |
| meanEta | -2.159453 |
| medianEta | -1.083637 |
| p10Eta | -4.847777 |
| regressionCount (pred > SAH) | 55 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.179602 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
