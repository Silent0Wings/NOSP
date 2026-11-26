# nosp_pred_eval (root) -- early_seed7 part 6

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 570 |
| etaPooled (GATE) | 0.482406 |
| costRatio (GATE, < 1) | 0.998730 |
| oracleCostRatio | 0.997367 |
| meanEta | 0.073689 |
| medianEta | 0.666667 |
| p10Eta | -1.000000 |
| regressionCount (pred > SAH) | 165 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 24 |
| population b meanEta | 0.991319 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
