# nosp_pred_eval (tree) -- seed42_b1_k2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -0.533362 |
| costRatio (GATE, < 1) | 1.009978 |
| oracleCostRatio | 0.981292 |
| meanEta | -1.067095 |
| medianEta | -0.561723 |
| p10Eta | -2.112240 |
| regressionCount (pred > SAH) | 47 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -0.618677 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
