# nosp_pred_eval (tree) -- seed1337_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -1.343594 |
| costRatio (GATE, < 1) | 1.025615 |
| oracleCostRatio | 0.980935 |
| meanEta | -2.071954 |
| medianEta | -1.273707 |
| p10Eta | -3.356007 |
| regressionCount (pred > SAH) | 253 |
| degenerateCount | 5 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 215 |
| population b meanEta | -1.365707 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
