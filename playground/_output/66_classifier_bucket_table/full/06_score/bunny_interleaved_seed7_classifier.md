# nosp_pred_eval (root) -- bunny_interleaved_seed7_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 648 |
| etaPooled (GATE) | 0.720417 |
| costRatio (GATE, < 1) | 0.989373 |
| oracleCostRatio | 0.985248 |
| meanEta | -0.575300 |
| medianEta | 0.359857 |
| p10Eta | -0.897111 |
| regressionCount (pred > SAH) | 233 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 330 |
| population b meanEta | 0.485071 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
