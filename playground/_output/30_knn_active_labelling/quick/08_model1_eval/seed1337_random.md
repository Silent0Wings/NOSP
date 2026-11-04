# nosp_pred_eval (root) -- random seed=1337 (trained on subset, scored on test)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -0.700339 |
| costRatio (GATE, < 1) | 1.027287 |
| oracleCostRatio | 0.961037 |
| meanEta | -1.755650 |
| medianEta | -0.600863 |
| p10Eta | -4.420301 |
| regressionCount (pred > SAH) | 44 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 52 |
| population b meanEta | -1.027473 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
