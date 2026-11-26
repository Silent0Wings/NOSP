# nosp_pred_eval (root) -- early_seed2024 part 2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.858024 |
| costRatio (GATE, < 1) | 0.960687 |
| oracleCostRatio | 0.954182 |
| meanEta | -0.059217 |
| medianEta | 1.000000 |
| p10Eta | 0.045000 |
| regressionCount (pred > SAH) | 59 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 261 |
| population b meanEta | 0.676933 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
