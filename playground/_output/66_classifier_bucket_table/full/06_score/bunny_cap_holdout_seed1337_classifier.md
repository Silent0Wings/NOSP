# nosp_pred_eval (root) -- bunny_cap_holdout_seed1337_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 972 |
| etaPooled (GATE) | 0.398675 |
| costRatio (GATE, < 1) | 0.994593 |
| oracleCostRatio | 0.986438 |
| meanEta | 0.069250 |
| medianEta | 0.280559 |
| p10Eta | -0.640532 |
| regressionCount (pred > SAH) | 300 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 577 |
| population b meanEta | 0.342837 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
