# nosp_pred_eval (root) -- interleaved best constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | 2.641212 |
| costRatio (GATE, < 1) | 1.035508 |
| oracleCostRatio | 1.013444 |
| meanEta | 0.038627 |
| medianEta | 0.339924 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 10 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 10 |
| population b meanEta | 0.236041 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
