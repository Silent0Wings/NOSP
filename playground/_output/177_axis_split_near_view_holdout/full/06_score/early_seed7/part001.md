# nosp_pred_eval (root) -- early_seed7 part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.747645 |
| costRatio (GATE, < 1) | 0.968174 |
| oracleCostRatio | 0.957432 |
| meanEta | -2.868317 |
| medianEta | 0.717639 |
| p10Eta | -2.300049 |
| regressionCount (pred > SAH) | 98 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 183 |
| population b meanEta | 0.758441 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
