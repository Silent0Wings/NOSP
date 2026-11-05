# nosp_pred_eval (tree) -- label_pca

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 240 |
| etaPooled (GATE) | 1.000000 |
| costRatio (GATE, < 1) | 1.054329 |
| oracleCostRatio | 1.054329 |
| meanEta | 0.025000 |
| medianEta | 0.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 234 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 2 |
| population b meanEta | 1.000000 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
