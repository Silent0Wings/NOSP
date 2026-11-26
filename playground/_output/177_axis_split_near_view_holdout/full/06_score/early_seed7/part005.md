# nosp_pred_eval (root) -- early_seed7 part 5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.803681 |
| costRatio (GATE, < 1) | 0.995020 |
| oracleCostRatio | 0.993803 |
| meanEta | 0.534775 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 93 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 139 |
| population b meanEta | 0.974755 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
