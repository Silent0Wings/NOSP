# nosp_pred_eval (tree) -- conditioned_elongated_diagonal_seed1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | -5.712009 |
| costRatio (GATE, < 1) | 1.272531 |
| oracleCostRatio | 0.952288 |
| meanEta | -11.676324 |
| medianEta | -4.116714 |
| p10Eta | -42.899023 |
| regressionCount (pred > SAH) | 14 |
| degenerateCount | 22 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 21 |
| population b meanEta | -6.734167 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
