# nosp_pred_eval (root) -- interleaved seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -1.398360 |
| costRatio (GATE, < 1) | 1.015968 |
| oracleCostRatio | 0.988581 |
| meanEta | -3.239700 |
| medianEta | 0.000000 |
| p10Eta | -4.670008 |
| regressionCount (pred > SAH) | 410 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 237 |
| population b meanEta | -0.356858 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
