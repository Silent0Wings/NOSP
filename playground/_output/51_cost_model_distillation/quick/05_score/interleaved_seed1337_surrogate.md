# nosp_pred_eval (root) -- interleaved_seed1337_surrogate

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.948033 |
| costRatio (GATE, < 1) | 1.033231 |
| oracleCostRatio | 0.964947 |
| meanEta | -1.561749 |
| medianEta | -0.408842 |
| p10Eta | -2.317485 |
| regressionCount (pred > SAH) | 13 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 14 |
| population b meanEta | -0.739175 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
