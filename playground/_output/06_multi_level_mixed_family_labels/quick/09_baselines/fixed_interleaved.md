# nosp_pred_eval (tree) -- interleaved best fixed tree

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 4 |
| etaPooled (GATE) | -0.373026 |
| costRatio (GATE, < 1) | 1.025601 |
| oracleCostRatio | 0.931368 |
| meanEta | -0.360443 |
| medianEta | -0.436491 |
| p10Eta | -0.694130 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 4 |
| population b meanEta | -0.360443 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
