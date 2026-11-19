# nosp_pred_eval (root) -- offset_bins_s1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.787986 |
| costRatio (GATE, < 1) | 0.991002 |
| oracleCostRatio | 0.988581 |
| meanEta | -0.969150 |
| medianEta | 0.144453 |
| p10Eta | -1.140301 |
| regressionCount (pred > SAH) | 278 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 237 |
| population b meanEta | 0.524878 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
