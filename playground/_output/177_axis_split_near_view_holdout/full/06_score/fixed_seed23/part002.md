# nosp_pred_eval (root) -- fixed_seed23 part 2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.846864 |
| costRatio (GATE, < 1) | 0.993734 |
| oracleCostRatio | 0.992601 |
| meanEta | 0.422623 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 97 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 145 |
| population b meanEta | 0.989598 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
