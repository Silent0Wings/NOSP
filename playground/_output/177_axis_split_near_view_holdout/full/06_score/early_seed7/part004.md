# nosp_pred_eval (root) -- early_seed7 part 4

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.889110 |
| costRatio (GATE, < 1) | 0.985785 |
| oracleCostRatio | 0.984013 |
| meanEta | 0.398068 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 98 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 217 |
| population b meanEta | 0.988262 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
