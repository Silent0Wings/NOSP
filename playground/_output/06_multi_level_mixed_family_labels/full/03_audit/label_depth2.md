# nosp_pred_eval (tree) -- label tree depth <= 2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 1000 |
| etaPooled (GATE) | 0.665729 |
| costRatio (GATE, < 1) | 0.985661 |
| oracleCostRatio | 0.978461 |
| meanEta | 0.608986 |
| medianEta | 0.670461 |
| p10Eta | 0.297517 |
| regressionCount (pred > SAH) | 45 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 884 |
| population b meanEta | 0.669054 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
