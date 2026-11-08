# nosp_pred_eval (tree) -- dragon_res4_seed1337_cand10

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 287 |
| etaPooled (GATE) | -0.055498 |
| costRatio (GATE, < 1) | 1.002508 |
| oracleCostRatio | 0.954804 |
| meanEta | -0.121225 |
| medianEta | -0.010050 |
| p10Eta | -0.757528 |
| regressionCount (pred > SAH) | 150 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 287 |
| population b meanEta | -0.121225 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
