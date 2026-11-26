# nosp_pred_eval (root) -- early_seed23 part 6

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 570 |
| etaPooled (GATE) | 0.483883 |
| costRatio (GATE, < 1) | 0.998726 |
| oracleCostRatio | 0.997367 |
| meanEta | 0.157623 |
| medianEta | 0.500000 |
| p10Eta | -1.000000 |
| regressionCount (pred > SAH) | 173 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 24 |
| population b meanEta | 0.991319 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
