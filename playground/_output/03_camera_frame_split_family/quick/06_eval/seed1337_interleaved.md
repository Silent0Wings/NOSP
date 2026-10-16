# nosp_pred_eval (root) -- interleaved seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | -8.472216 |
| costRatio (GATE, < 1) | 1.076385 |
| oracleCostRatio | 0.990984 |
| meanEta | -1.289396 |
| medianEta | 0.000000 |
| p10Eta | -4.901724 |
| regressionCount (pred > SAH) | 17 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -2.196367 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
