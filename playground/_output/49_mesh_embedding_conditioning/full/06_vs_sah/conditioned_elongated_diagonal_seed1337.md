# nosp_pred_eval (tree) -- conditioned_elongated_diagonal_seed1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 240 |
| etaPooled (GATE) | -14.927559 |
| costRatio (GATE, < 1) | 1.223214 |
| oracleCostRatio | 0.985047 |
| meanEta | -94.926542 |
| medianEta | -7.395731 |
| p10Eta | -121.710548 |
| regressionCount (pred > SAH) | 240 |
| degenerateCount | 37 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 102 |
| population b meanEta | -11.018581 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
