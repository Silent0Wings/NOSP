# nosp_pred_eval (tree) -- dragon_res4_seed1337_cal2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.062788 |
| costRatio (GATE, < 1) | 1.002626 |
| oracleCostRatio | 0.958176 |
| meanEta | -0.155825 |
| medianEta | -0.065799 |
| p10Eta | -0.742657 |
| regressionCount (pred > SAH) | 69 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | -0.133403 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
