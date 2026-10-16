# nosp_pred_eval (tree) -- interleaved seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 100 |
| etaPooled (GATE) | -0.978703 |
| costRatio (GATE, < 1) | 1.020181 |
| oracleCostRatio | 0.979380 |
| meanEta | -1.551503 |
| medianEta | -0.766989 |
| p10Eta | -3.567792 |
| regressionCount (pred > SAH) | 90 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 84 |
| population b meanEta | -0.941236 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
