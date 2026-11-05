# nosp_pred_eval (tree) -- seed7_b1_k2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | 0.184524 |
| costRatio (GATE, < 1) | 0.985118 |
| oracleCostRatio | 0.919351 |
| meanEta | 0.096956 |
| medianEta | 0.000000 |
| p10Eta | -0.035294 |
| regressionCount (pred > SAH) | 1 |
| degenerateCount | 4 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | 0.096956 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
