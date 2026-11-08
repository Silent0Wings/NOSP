# nosp_pred_eval (root) -- bunny_interleaved_seed42_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 648 |
| etaPooled (GATE) | 0.732919 |
| costRatio (GATE, < 1) | 0.989188 |
| oracleCostRatio | 0.985248 |
| meanEta | -0.166657 |
| medianEta | 0.397381 |
| p10Eta | -0.863623 |
| regressionCount (pred > SAH) | 229 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 330 |
| population b meanEta | 0.494541 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
