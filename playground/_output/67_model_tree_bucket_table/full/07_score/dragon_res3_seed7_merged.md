# nosp_pred_eval (tree) -- dragon_res3_seed7_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | 0.051866 |
| costRatio (GATE, < 1) | 0.998441 |
| oracleCostRatio | 0.969950 |
| meanEta | -0.003825 |
| medianEta | 0.040297 |
| p10Eta | -0.540295 |
| regressionCount (pred > SAH) | 120 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 252 |
| population b meanEta | 0.017358 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
