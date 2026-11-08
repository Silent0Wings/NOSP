# nosp_pred_eval (tree) -- dragon_res4_seed7_cal9

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | 0.033602 |
| costRatio (GATE, < 1) | 0.998595 |
| oracleCostRatio | 0.958176 |
| meanEta | -0.003291 |
| medianEta | 0.027200 |
| p10Eta | -0.586778 |
| regressionCount (pred > SAH) | 52 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | -0.005621 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
