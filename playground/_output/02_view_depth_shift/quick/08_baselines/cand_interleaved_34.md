# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 3.031765 |
| costRatio (GATE, < 1) | 1.058046 |
| oracleCostRatio | 1.019146 |
| meanEta | -2.295638 |
| medianEta | 0.000000 |
| p10Eta | -0.781250 |
| regressionCount (pred > SAH) | 83 |
| degenerateCount | 108 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.701025 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
