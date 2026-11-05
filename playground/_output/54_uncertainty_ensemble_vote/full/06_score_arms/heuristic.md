# nosp_pred_eval (tree) -- heuristic

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 40 |
| etaPooled (GATE) | -1.429220 |
| costRatio (GATE, < 1) | 1.026976 |
| oracleCostRatio | 0.981125 |
| meanEta | -2.932281 |
| medianEta | -1.429273 |
| p10Eta | -6.678035 |
| regressionCount (pred > SAH) | 39 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 34 |
| population b meanEta | -1.433931 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
