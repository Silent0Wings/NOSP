# nosp_pred_eval (root) -- bunny_seed7_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.445601 |
| costRatio (GATE, < 1) | 0.994014 |
| oracleCostRatio | 0.986567 |
| meanEta | 0.176313 |
| medianEta | 0.165174 |
| p10Eta | -0.425301 |
| regressionCount (pred > SAH) | 77 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 131 |
| population b meanEta | 0.315296 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
