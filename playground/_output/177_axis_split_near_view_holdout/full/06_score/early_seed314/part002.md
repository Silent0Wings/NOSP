# nosp_pred_eval (root) -- early_seed314 part 2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.865014 |
| costRatio (GATE, < 1) | 0.960367 |
| oracleCostRatio | 0.954182 |
| meanEta | 0.397233 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 57 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 261 |
| population b meanEta | 0.616570 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
