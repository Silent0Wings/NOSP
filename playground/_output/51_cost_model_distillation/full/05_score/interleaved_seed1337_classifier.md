# nosp_pred_eval (root) -- interleaved_seed1337_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.716061 |
| costRatio (GATE, < 1) | 0.989619 |
| oracleCostRatio | 0.985503 |
| meanEta | -0.620149 |
| medianEta | 0.386577 |
| p10Eta | -0.967802 |
| regressionCount (pred > SAH) | 203 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 284 |
| population b meanEta | 0.497382 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
