# nosp_pred_eval (tree) -- cap_holdout seed=2024

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 5 |
| etaPooled (GATE) | -0.518245 |
| costRatio (GATE, < 1) | 1.043274 |
| oracleCostRatio | 0.916498 |
| meanEta | -0.588427 |
| medianEta | -0.416012 |
| p10Eta | -1.295948 |
| regressionCount (pred > SAH) | 4 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 5 |
| population b meanEta | -0.588427 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
