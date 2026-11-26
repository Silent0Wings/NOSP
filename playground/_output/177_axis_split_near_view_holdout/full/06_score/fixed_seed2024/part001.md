# nosp_pred_eval (root) -- fixed_seed2024 part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.907524 |
| costRatio (GATE, < 1) | 0.964301 |
| oracleCostRatio | 0.960663 |
| meanEta | -0.433796 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 71 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 275 |
| population b meanEta | 0.870777 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
