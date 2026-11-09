# nosp_pred_eval (root) -- dragon_res3_seed7_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.749932 |
| costRatio (GATE, < 1) | 0.985049 |
| oracleCostRatio | 0.980063 |
| meanEta | 0.276845 |
| medianEta | 0.572534 |
| p10Eta | -0.446794 |
| regressionCount (pred > SAH) | 50 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 160 |
| population b meanEta | 0.553928 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
