# nosp_pred_eval (tree) -- interleaved label root only

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 100 |
| etaPooled (GATE) | 0.318511 |
| costRatio (GATE, < 1) | 0.993432 |
| oracleCostRatio | 0.979380 |
| meanEta | 0.319068 |
| medianEta | 0.294032 |
| p10Eta | 0.000274 |
| regressionCount (pred > SAH) | 10 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 84 |
| population b meanEta | 0.314957 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
