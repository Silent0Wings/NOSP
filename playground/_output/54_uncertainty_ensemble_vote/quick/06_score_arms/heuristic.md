# nosp_pred_eval (tree) -- heuristic

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 4 |
| etaPooled (GATE) | -0.227614 |
| costRatio (GATE, < 1) | 1.015726 |
| oracleCostRatio | 0.930909 |
| meanEta | -0.373830 |
| medianEta | -0.108954 |
| p10Eta | -1.049844 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 4 |
| population b meanEta | -0.373830 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
