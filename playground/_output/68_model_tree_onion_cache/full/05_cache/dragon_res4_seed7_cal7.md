# nosp_pred_eval (tree) -- dragon_res4_seed7_cal7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | 0.031116 |
| costRatio (GATE, < 1) | 0.998699 |
| oracleCostRatio | 0.958176 |
| meanEta | -0.010284 |
| medianEta | 0.027200 |
| p10Eta | -0.583904 |
| regressionCount (pred > SAH) | 51 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | -0.010793 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
