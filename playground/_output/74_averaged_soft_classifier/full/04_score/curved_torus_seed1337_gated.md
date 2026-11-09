# nosp_pred_eval (root) -- curved_torus_seed1337_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | -0.720023 |
| costRatio (GATE, < 1) | 1.002952 |
| oracleCostRatio | 0.995901 |
| meanEta | -5.024554 |
| medianEta | 0.006179 |
| p10Eta | -1.587524 |
| regressionCount (pred > SAH) | 70 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 32 |
| population b meanEta | 0.303541 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
