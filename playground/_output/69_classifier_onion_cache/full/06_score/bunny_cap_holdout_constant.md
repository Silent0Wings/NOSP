# nosp_pred_eval (root) -- bunny_cap_holdout_constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 972 |
| etaPooled (GATE) | 0.030732 |
| costRatio (GATE, < 1) | 0.999583 |
| oracleCostRatio | 0.986438 |
| meanEta | 0.000997 |
| medianEta | 0.004250 |
| p10Eta | -0.344233 |
| regressionCount (pred > SAH) | 469 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 577 |
| population b meanEta | -0.006098 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
