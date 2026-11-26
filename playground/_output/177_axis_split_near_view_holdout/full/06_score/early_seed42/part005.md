# nosp_pred_eval (root) -- early_seed42 part 5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.810526 |
| costRatio (GATE, < 1) | 0.994977 |
| oracleCostRatio | 0.993803 |
| meanEta | 0.561035 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 87 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 139 |
| population b meanEta | 0.972419 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
