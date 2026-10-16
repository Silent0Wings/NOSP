# nosp_pred_eval (root) -- interleaved seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | 2.744789 |
| costRatio (GATE, < 1) | 1.036900 |
| oracleCostRatio | 1.013444 |
| meanEta | -0.462700 |
| medianEta | 0.000000 |
| p10Eta | -0.459967 |
| regressionCount (pred > SAH) | 13 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 10 |
| population b meanEta | 0.250918 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
