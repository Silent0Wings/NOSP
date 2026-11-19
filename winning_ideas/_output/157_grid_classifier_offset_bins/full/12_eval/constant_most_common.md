# nosp_pred_eval (root) -- constant_most_common

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -0.798203 |
| costRatio (GATE, < 1) | 1.009115 |
| oracleCostRatio | 0.988581 |
| meanEta | -2.938894 |
| medianEta | -0.252525 |
| p10Eta | -3.034597 |
| regressionCount (pred > SAH) | 496 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 237 |
| population b meanEta | -0.258161 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
