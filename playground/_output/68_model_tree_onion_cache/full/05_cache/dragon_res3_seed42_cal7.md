# nosp_pred_eval (tree) -- dragon_res3_seed42_cal7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.069076 |
| costRatio (GATE, < 1) | 1.002184 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.171625 |
| medianEta | -0.051408 |
| p10Eta | -0.976178 |
| regressionCount (pred > SAH) | 64 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.171625 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
