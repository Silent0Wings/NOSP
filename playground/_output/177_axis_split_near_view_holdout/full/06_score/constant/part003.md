# nosp_pred_eval (root) -- constant part 3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.000000 |
| costRatio (GATE, < 1) | 1.000000 |
| oracleCostRatio | 0.965362 |
| meanEta | 0.250000 |
| medianEta | 0.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 0 |
| degenerateCount | 600 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 254 |
| population b meanEta | 0.000000 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
