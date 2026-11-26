# nosp_pred_eval (root) -- early_seed1337 part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 480 |
| etaPooled (GATE) | -0.447397 |
| costRatio (GATE, < 1) | 1.008737 |
| oracleCostRatio | 0.980473 |
| meanEta | -0.113155 |
| medianEta | 0.000000 |
| p10Eta | -1.785000 |
| regressionCount (pred > SAH) | 211 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 290 |
| population b meanEta | -0.329705 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
