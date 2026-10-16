# nosp_pred_eval (tree) -- label tree depth <= 3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 1000 |
| etaPooled (GATE) | 1.000000 |
| costRatio (GATE, < 1) | 0.978461 |
| oracleCostRatio | 0.978461 |
| meanEta | 0.992000 |
| medianEta | 1.000000 |
| p10Eta | 1.000000 |
| regressionCount (pred > SAH) | 8 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 884 |
| population b meanEta | 1.000000 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
