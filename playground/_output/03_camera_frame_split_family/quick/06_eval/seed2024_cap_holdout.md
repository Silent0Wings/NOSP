# nosp_pred_eval (root) -- cap_holdout seed=2024

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 30 |
| etaPooled (GATE) | 108.509457 |
| costRatio (GATE, < 1) | 1.064630 |
| oracleCostRatio | 1.000596 |
| meanEta | -0.857446 |
| medianEta | -0.015974 |
| p10Eta | -3.028831 |
| regressionCount (pred > SAH) | 24 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 17 |
| population b meanEta | -1.532291 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
