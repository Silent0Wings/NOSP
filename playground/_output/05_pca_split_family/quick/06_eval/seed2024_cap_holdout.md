# nosp_pred_eval (root) -- cap_holdout seed=2024

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 30 |
| etaPooled (GATE) | 1.914520 |
| costRatio (GATE, < 1) | 1.045447 |
| oracleCostRatio | 1.023738 |
| meanEta | -1.187844 |
| medianEta | 0.000000 |
| p10Eta | -1.920054 |
| regressionCount (pred > SAH) | 21 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 10 |
| population b meanEta | -0.255495 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
