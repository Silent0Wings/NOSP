# nosp_pred_eval (root) -- early_seed2024 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -0.635742 |
| costRatio (GATE, < 1) | 1.038585 |
| oracleCostRatio | 0.939308 |
| meanEta | -5.213707 |
| medianEta | -0.333333 |
| p10Eta | -11.493879 |
| regressionCount (pred > SAH) | 445 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 364 |
| population b meanEta | -1.223903 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
