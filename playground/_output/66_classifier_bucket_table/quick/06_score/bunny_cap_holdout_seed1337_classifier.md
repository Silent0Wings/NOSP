# nosp_pred_eval (root) -- bunny_cap_holdout_seed1337_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.038179 |
| costRatio (GATE, < 1) | 1.001104 |
| oracleCostRatio | 0.971083 |
| meanEta | -0.021072 |
| medianEta | 0.000000 |
| p10Eta | -0.498779 |
| regressionCount (pred > SAH) | 5 |
| degenerateCount | 10 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 12 |
| population b meanEta | -0.114941 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
