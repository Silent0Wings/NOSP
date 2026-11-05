# nosp_pred_eval (root) -- interleaved_seed42_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.755419 |
| costRatio (GATE, < 1) | 0.989049 |
| oracleCostRatio | 0.985503 |
| meanEta | -0.665948 |
| medianEta | 0.426743 |
| p10Eta | -1.169757 |
| regressionCount (pred > SAH) | 204 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 284 |
| population b meanEta | 0.510216 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
