# nosp_pred_eval (root) -- early_seed2024 part 3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.859357 |
| costRatio (GATE, < 1) | 0.970234 |
| oracleCostRatio | 0.965362 |
| meanEta | -0.350989 |
| medianEta | 1.000000 |
| p10Eta | -0.326636 |
| regressionCount (pred > SAH) | 114 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 254 |
| population b meanEta | 0.848102 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
