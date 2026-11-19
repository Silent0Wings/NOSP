# nosp_pred_eval (tree) -- dragon_res3_seed42_cand5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 675 |
| etaPooled (GATE) | -0.115564 |
| costRatio (GATE, < 1) | 1.003682 |
| oracleCostRatio | 0.968143 |
| meanEta | -0.217133 |
| medianEta | -0.149893 |
| p10Eta | -0.922378 |
| regressionCount (pred > SAH) | 391 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 667 |
| population b meanEta | -0.192155 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
