# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 754 |
| etaPooled (GATE) | -0.224967 |
| costRatio (GATE, < 1) | 1.007094 |
| oracleCostRatio | 0.968464 |
| meanEta | -0.346932 |
| medianEta | -0.259308 |
| p10Eta | -1.108952 |
| regressionCount (pred > SAH) | 508 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 745 |
| population b meanEta | -0.323990 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
