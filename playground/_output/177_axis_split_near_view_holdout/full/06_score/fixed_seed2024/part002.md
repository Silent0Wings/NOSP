# nosp_pred_eval (root) -- fixed_seed2024 part 2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.865074 |
| costRatio (GATE, < 1) | 0.993600 |
| oracleCostRatio | 0.992601 |
| meanEta | 0.471997 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 92 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 145 |
| population b meanEta | 0.993966 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
