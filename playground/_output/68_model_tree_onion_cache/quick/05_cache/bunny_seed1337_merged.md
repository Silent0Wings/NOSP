# nosp_pred_eval (tree) -- bunny_seed1337_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.150730 |
| costRatio (GATE, < 1) | 1.011025 |
| oracleCostRatio | 0.926855 |
| meanEta | -0.324074 |
| medianEta | -0.181160 |
| p10Eta | -1.011330 |
| regressionCount (pred > SAH) | 4 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.324074 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
