# nosp_pred_eval (tree) -- dragon_res4_seed1337_cal7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.071069 |
| costRatio (GATE, < 1) | 1.002972 |
| oracleCostRatio | 0.958176 |
| meanEta | -0.181815 |
| medianEta | -0.078583 |
| p10Eta | -0.955134 |
| regressionCount (pred > SAH) | 65 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | -0.159621 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
