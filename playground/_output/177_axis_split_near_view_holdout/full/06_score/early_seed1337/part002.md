# nosp_pred_eval (root) -- early_seed1337 part 2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.831110 |
| costRatio (GATE, < 1) | 0.961921 |
| oracleCostRatio | 0.954182 |
| meanEta | 0.085586 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 75 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 261 |
| population b meanEta | 0.651584 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
