# nosp_pred_eval (tree) -- seed1337_tree10

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -2.025757 |
| costRatio (GATE, < 1) | 1.037899 |
| oracleCostRatio | 0.981292 |
| meanEta | -4.335615 |
| medianEta | -1.752564 |
| p10Eta | -6.414302 |
| regressionCount (pred > SAH) | 57 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -2.112476 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
