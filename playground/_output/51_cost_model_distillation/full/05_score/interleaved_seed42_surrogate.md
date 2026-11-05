# nosp_pred_eval (root) -- interleaved_seed42_surrogate

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.487795 |
| costRatio (GATE, < 1) | 0.992928 |
| oracleCostRatio | 0.985503 |
| meanEta | -0.975330 |
| medianEta | 0.180170 |
| p10Eta | -1.497977 |
| regressionCount (pred > SAH) | 253 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 284 |
| population b meanEta | 0.370619 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
