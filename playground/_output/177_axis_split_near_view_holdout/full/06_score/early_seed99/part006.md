# nosp_pred_eval (root) -- early_seed99 part 6

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 570 |
| etaPooled (GATE) | 0.427913 |
| costRatio (GATE, < 1) | 0.998873 |
| oracleCostRatio | 0.997367 |
| meanEta | 0.125665 |
| medianEta | 0.500000 |
| p10Eta | -1.004004 |
| regressionCount (pred > SAH) | 197 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 24 |
| population b meanEta | 0.950158 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
