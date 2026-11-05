# nosp_pred_eval (root) -- interleaved seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | -2.523676 |
| costRatio (GATE, < 1) | 1.072609 |
| oracleCostRatio | 0.971229 |
| meanEta | -1.971381 |
| medianEta | -1.291267 |
| p10Eta | -5.930337 |
| regressionCount (pred > SAH) | 20 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 19 |
| population b meanEta | -2.445324 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
