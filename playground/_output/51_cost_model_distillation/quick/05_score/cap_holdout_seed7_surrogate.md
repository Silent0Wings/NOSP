# nosp_pred_eval (root) -- cap_holdout_seed7_surrogate

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.848017 |
| costRatio (GATE, < 1) | 1.024522 |
| oracleCostRatio | 0.971083 |
| meanEta | -1.800724 |
| medianEta | -0.233368 |
| p10Eta | -6.621004 |
| regressionCount (pred > SAH) | 12 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 12 |
| population b meanEta | -0.284478 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
