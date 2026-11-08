# nosp_pred_eval (tree) -- dragon_res4_seed1337_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.531397 |
| costRatio (GATE, < 1) | 1.033530 |
| oracleCostRatio | 0.936901 |
| meanEta | -0.661149 |
| medianEta | -0.832482 |
| p10Eta | -1.170476 |
| regressionCount (pred > SAH) | 5 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.661149 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
