# nosp_pred_eval (root) -- cap_holdout seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 30 |
| etaPooled (GATE) | 2.533129 |
| costRatio (GATE, < 1) | 1.027324 |
| oracleCostRatio | 1.010787 |
| meanEta | -0.562463 |
| medianEta | 1.000000 |
| p10Eta | -3.620010 |
| regressionCount (pred > SAH) | 7 |
| degenerateCount | 21 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 8 |
| population b meanEta | -0.807449 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
