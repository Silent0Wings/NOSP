# nosp_pred_eval (root) -- early_seed99 part 4

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.866517 |
| costRatio (GATE, < 1) | 0.986147 |
| oracleCostRatio | 0.984013 |
| meanEta | 0.197361 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 100 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 217 |
| population b meanEta | 0.977092 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
