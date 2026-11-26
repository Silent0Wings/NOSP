# nosp_pred_eval (root) -- early_seed1337 part 3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.861517 |
| costRatio (GATE, < 1) | 0.970159 |
| oracleCostRatio | 0.965362 |
| meanEta | -0.874493 |
| medianEta | 1.000000 |
| p10Eta | -0.373218 |
| regressionCount (pred > SAH) | 124 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 254 |
| population b meanEta | 0.817067 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
