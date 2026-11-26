# nosp_pred_eval (root) -- early_seed2024 part 6

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 570 |
| etaPooled (GATE) | 0.454067 |
| costRatio (GATE, < 1) | 0.998804 |
| oracleCostRatio | 0.997367 |
| meanEta | 0.114707 |
| medianEta | 0.514706 |
| p10Eta | -1.333333 |
| regressionCount (pred > SAH) | 187 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 24 |
| population b meanEta | 0.977431 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
