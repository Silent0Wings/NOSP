# nosp_pred_eval (root) -- interleaved_1337_planes

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | 0.352683 |
| costRatio (GATE, < 1) | 0.995987 |
| oracleCostRatio | 0.988621 |
| meanEta | -0.768270 |
| medianEta | 0.088430 |
| p10Eta | -3.384172 |
| regressionCount (pred > SAH) | 14 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 12 |
| population b meanEta | 0.161234 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
