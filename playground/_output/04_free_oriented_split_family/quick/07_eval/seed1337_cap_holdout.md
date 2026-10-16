# nosp_pred_eval (root) -- cap_holdout seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 30 |
| etaPooled (GATE) | -1.590321 |
| costRatio (GATE, < 1) | 1.031317 |
| oracleCostRatio | 0.980308 |
| meanEta | -1.592320 |
| medianEta | -0.500000 |
| p10Eta | -5.290948 |
| regressionCount (pred > SAH) | 18 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 20 |
| population b meanEta | -0.508168 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
