# nosp_pred_eval (tree) -- dragon_res4_seed42_cal5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | 0.074832 |
| costRatio (GATE, < 1) | 0.996870 |
| oracleCostRatio | 0.958176 |
| meanEta | 0.029222 |
| medianEta | 0.100480 |
| p10Eta | -0.494164 |
| regressionCount (pred > SAH) | 46 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | 0.041759 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
