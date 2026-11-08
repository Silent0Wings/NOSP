# nosp_pred_eval (tree) -- bunny_seed1337_cal2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | 0.039775 |
| costRatio (GATE, < 1) | 0.996100 |
| oracleCostRatio | 0.901939 |
| meanEta | -0.119781 |
| medianEta | 0.119550 |
| p10Eta | -0.512562 |
| regressionCount (pred > SAH) | 1 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -0.119781 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
