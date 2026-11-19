# nosp_pred_eval (root) -- dragon_res3_interleaved_seed1337_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.606267 |
| costRatio (GATE, < 1) | 1.023898 |
| oracleCostRatio | 0.960582 |
| meanEta | -0.723210 |
| medianEta | -0.017250 |
| p10Eta | -3.668957 |
| regressionCount (pred > SAH) | 10 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -1.001186 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
