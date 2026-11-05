# nosp_pred_eval (root) -- interleaved_seed7_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.756583 |
| costRatio (GATE, < 1) | 0.989032 |
| oracleCostRatio | 0.985503 |
| meanEta | -0.731874 |
| medianEta | 0.383901 |
| p10Eta | -1.151609 |
| regressionCount (pred > SAH) | 209 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 284 |
| population b meanEta | 0.496844 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
