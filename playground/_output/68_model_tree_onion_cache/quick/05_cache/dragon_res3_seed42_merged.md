# nosp_pred_eval (tree) -- dragon_res3_seed42_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | 0.089814 |
| costRatio (GATE, < 1) | 0.993374 |
| oracleCostRatio | 0.926224 |
| meanEta | 0.119173 |
| medianEta | 0.152447 |
| p10Eta | -0.100863 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | 0.119173 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
