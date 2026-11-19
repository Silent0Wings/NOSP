# nosp_pred_eval (tree) -- dragon_res3_seed7_cal7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.133069 |
| costRatio (GATE, < 1) | 1.004207 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.196741 |
| medianEta | -0.105966 |
| p10Eta | -0.769802 |
| regressionCount (pred > SAH) | 66 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.196741 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
