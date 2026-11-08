# nosp_pred_eval (tree) -- dragon_res4_seed42_cal9

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | -0.458823 |
| costRatio (GATE, < 1) | 1.039792 |
| oracleCostRatio | 0.913275 |
| meanEta | -0.600901 |
| medianEta | -0.693268 |
| p10Eta | -0.890748 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -0.600901 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
