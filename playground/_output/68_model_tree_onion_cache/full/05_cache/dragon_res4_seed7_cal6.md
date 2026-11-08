# nosp_pred_eval (tree) -- dragon_res4_seed7_cal6

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | 0.018593 |
| costRatio (GATE, < 1) | 0.999222 |
| oracleCostRatio | 0.958176 |
| meanEta | -0.026041 |
| medianEta | 0.015789 |
| p10Eta | -0.589834 |
| regressionCount (pred > SAH) | 54 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | -0.026688 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
