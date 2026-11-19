# nosp_pred_eval (tree) -- seed1337_control

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.119048 |
| costRatio (GATE, < 1) | 1.009601 |
| oracleCostRatio | 0.919351 |
| meanEta | -0.219641 |
| medianEta | -0.057971 |
| p10Eta | -0.600952 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 3 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.219641 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
