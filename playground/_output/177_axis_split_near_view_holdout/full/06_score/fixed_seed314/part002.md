# nosp_pred_eval (root) -- fixed_seed314 part 2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.872799 |
| costRatio (GATE, < 1) | 0.993542 |
| oracleCostRatio | 0.992601 |
| meanEta | 0.451663 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 94 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 145 |
| population b meanEta | 0.996264 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
