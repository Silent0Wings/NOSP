# nosp_pred_eval (root) -- lookup part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.791610 |
| costRatio (GATE, < 1) | 0.951955 |
| oracleCostRatio | 0.939308 |
| meanEta | 0.281115 |
| medianEta | 0.780778 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 124 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 364 |
| population b meanEta | 0.621130 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
