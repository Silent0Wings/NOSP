# nosp_pred_eval (root) -- interleaved_constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -0.020302 |
| costRatio (GATE, < 1) | 1.000294 |
| oracleCostRatio | 0.985503 |
| meanEta | -0.706739 |
| medianEta | 0.000696 |
| p10Eta | -0.708552 |
| regressionCount (pred > SAH) | 299 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 284 |
| population b meanEta | 0.024080 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
