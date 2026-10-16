# nosp_pred_eval (root) -- cap_holdout best constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 30 |
| etaPooled (GATE) | 0.144556 |
| costRatio (GATE, < 1) | 0.997153 |
| oracleCostRatio | 0.980308 |
| meanEta | 0.006104 |
| medianEta | 0.206334 |
| p10Eta | -1.799384 |
| regressionCount (pred > SAH) | 11 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 20 |
| population b meanEta | -0.108460 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
