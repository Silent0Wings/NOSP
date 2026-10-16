# nosp_pred_eval (tree) -- interleaved fixed tree of view 799 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | 0.100761 |
| costRatio (GATE, < 1) | 0.997814 |
| oracleCostRatio | 0.978301 |
| meanEta | 0.087889 |
| medianEta | 0.174572 |
| p10Eta | -0.620944 |
| regressionCount (pred > SAH) | 287 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | 0.115056 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
