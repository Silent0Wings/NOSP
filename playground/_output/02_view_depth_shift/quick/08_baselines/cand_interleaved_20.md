# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 3.502419 |
| costRatio (GATE, < 1) | 1.067057 |
| oracleCostRatio | 1.019146 |
| meanEta | -1.299998 |
| medianEta | 0.000000 |
| p10Eta | -1.666492 |
| regressionCount (pred > SAH) | 143 |
| degenerateCount | 15 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.616000 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
