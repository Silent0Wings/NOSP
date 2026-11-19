# nosp_pred_eval (root) -- interleaved_seed1337_surrogate

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.550982 |
| costRatio (GATE, < 1) | 0.992012 |
| oracleCostRatio | 0.985503 |
| meanEta | -0.897080 |
| medianEta | 0.189061 |
| p10Eta | -1.383965 |
| regressionCount (pred > SAH) | 242 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 284 |
| population b meanEta | 0.370080 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
