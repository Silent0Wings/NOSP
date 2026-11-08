# nosp_pred_eval (tree) -- heuristic

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -1.559865 |
| costRatio (GATE, < 1) | 1.029738 |
| oracleCostRatio | 0.980935 |
| meanEta | -3.020801 |
| medianEta | -1.432009 |
| p10Eta | -3.566355 |
| regressionCount (pred > SAH) | 254 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 215 |
| population b meanEta | -1.474996 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
