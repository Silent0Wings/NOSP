# nosp_pred_eval (root) -- interleaved_seed7_surrogate

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.514848 |
| costRatio (GATE, < 1) | 0.992536 |
| oracleCostRatio | 0.985503 |
| meanEta | -0.771366 |
| medianEta | 0.255435 |
| p10Eta | -1.462745 |
| regressionCount (pred > SAH) | 245 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 284 |
| population b meanEta | 0.406132 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
