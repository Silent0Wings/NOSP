# nosp_pred_eval (tree) -- label tree depth <= 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 1000 |
| etaPooled (GATE) | 0.319495 |
| costRatio (GATE, < 1) | 0.993118 |
| oracleCostRatio | 0.978461 |
| meanEta | 0.311978 |
| medianEta | 0.311102 |
| p10Eta | -0.003990 |
| regressionCount (pred > SAH) | 104 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 884 |
| population b meanEta | 0.314949 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
