# nosp_pred_eval (tree) -- bunny_seed42_model

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | 0.089416 |
| costRatio (GATE, < 1) | 0.993460 |
| oracleCostRatio | 0.926855 |
| meanEta | 0.003734 |
| medianEta | 0.067792 |
| p10Eta | -0.383724 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | 0.003734 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
