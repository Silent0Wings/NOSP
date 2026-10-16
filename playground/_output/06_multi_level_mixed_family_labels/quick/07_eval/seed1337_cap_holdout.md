# nosp_pred_eval (tree) -- cap_holdout seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 5 |
| etaPooled (GATE) | -0.433784 |
| costRatio (GATE, < 1) | 1.036222 |
| oracleCostRatio | 0.916498 |
| meanEta | -0.450072 |
| medianEta | -0.418033 |
| p10Eta | -0.820169 |
| regressionCount (pred > SAH) | 4 |
| degenerateCount | 1 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 5 |
| population b meanEta | -0.450072 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
