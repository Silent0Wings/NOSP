# nosp_pred_eval (tree) -- axis-only label tree depth <= 2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 1000 |
| etaPooled (GATE) | 0.593460 |
| costRatio (GATE, < 1) | 0.987217 |
| oracleCostRatio | 0.978461 |
| meanEta | 0.514181 |
| medianEta | 0.590194 |
| p10Eta | 0.147969 |
| regressionCount (pred > SAH) | 66 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 884 |
| population b meanEta | 0.601743 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
