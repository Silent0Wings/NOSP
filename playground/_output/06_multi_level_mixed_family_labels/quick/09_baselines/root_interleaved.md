# nosp_pred_eval (tree) -- interleaved label root only

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 4 |
| etaPooled (GATE) | 0.690158 |
| costRatio (GATE, < 1) | 0.952633 |
| oracleCostRatio | 0.931368 |
| meanEta | 0.691989 |
| medianEta | 0.732672 |
| p10Eta | 0.551882 |
| regressionCount (pred > SAH) | 0 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 4 |
| population b meanEta | 0.691989 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
