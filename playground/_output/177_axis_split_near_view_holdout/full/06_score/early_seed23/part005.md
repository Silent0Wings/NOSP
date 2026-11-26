# nosp_pred_eval (root) -- early_seed23 part 5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.828614 |
| costRatio (GATE, < 1) | 0.994865 |
| oracleCostRatio | 0.993803 |
| meanEta | 0.550218 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 78 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 139 |
| population b meanEta | 0.975971 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
