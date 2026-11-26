# nosp_pred_eval (root) -- early_seed314 part 3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.796492 |
| costRatio (GATE, < 1) | 0.972411 |
| oracleCostRatio | 0.965362 |
| meanEta | 0.185426 |
| medianEta | 1.000000 |
| p10Eta | -0.556080 |
| regressionCount (pred > SAH) | 152 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 254 |
| population b meanEta | 0.768169 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
