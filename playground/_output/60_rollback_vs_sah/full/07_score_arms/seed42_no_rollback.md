# nosp_pred_eval (tree) -- seed42_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -1.433798 |
| costRatio (GATE, < 1) | 1.027335 |
| oracleCostRatio | 0.980935 |
| meanEta | -2.436283 |
| medianEta | -1.423858 |
| p10Eta | -3.561434 |
| regressionCount (pred > SAH) | 249 |
| degenerateCount | 6 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 215 |
| population b meanEta | -1.454100 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
