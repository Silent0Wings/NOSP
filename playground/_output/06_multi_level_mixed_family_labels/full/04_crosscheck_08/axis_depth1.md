# nosp_pred_eval (tree) -- axis-only label tree depth <= 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 1000 |
| etaPooled (GATE) | 0.301820 |
| costRatio (GATE, < 1) | 0.993499 |
| oracleCostRatio | 0.978461 |
| meanEta | 0.283004 |
| medianEta | 0.280258 |
| p10Eta | -0.037177 |
| regressionCount (pred > SAH) | 127 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 884 |
| population b meanEta | 0.296888 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
