# nosp_pred_eval (root) -- interleaved best constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | -0.248085 |
| costRatio (GATE, < 1) | 1.007138 |
| oracleCostRatio | 0.971229 |
| meanEta | -0.169772 |
| medianEta | 0.000000 |
| p10Eta | -1.201704 |
| regressionCount (pred > SAH) | 13 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 19 |
| population b meanEta | -0.222870 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
