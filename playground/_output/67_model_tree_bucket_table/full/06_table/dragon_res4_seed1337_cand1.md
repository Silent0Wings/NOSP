# nosp_pred_eval (tree) -- dragon_res4_seed1337_cand1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 768 |
| etaPooled (GATE) | -0.001091 |
| costRatio (GATE, < 1) | 1.000047 |
| oracleCostRatio | 0.957213 |
| meanEta | -0.086748 |
| medianEta | -0.020068 |
| p10Eta | -0.789491 |
| regressionCount (pred > SAH) | 398 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 767 |
| population b meanEta | -0.083325 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
