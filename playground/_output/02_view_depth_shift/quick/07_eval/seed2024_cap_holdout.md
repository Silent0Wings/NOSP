# nosp_pred_eval (root) -- cap_holdout seed=2024

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 30 |
| etaPooled (GATE) | 6.472961 |
| costRatio (GATE, < 1) | 1.069822 |
| oracleCostRatio | 1.010787 |
| meanEta | -1.994926 |
| medianEta | 0.000000 |
| p10Eta | -7.545601 |
| regressionCount (pred > SAH) | 18 |
| degenerateCount | 11 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 8 |
| population b meanEta | -1.205555 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
