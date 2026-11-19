# nosp_pred_eval (root) -- bunny_seed42_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.363883 |
| costRatio (GATE, < 1) | 0.995112 |
| oracleCostRatio | 0.986567 |
| meanEta | 0.092015 |
| medianEta | 0.110206 |
| p10Eta | -0.367452 |
| regressionCount (pred > SAH) | 84 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 131 |
| population b meanEta | 0.266359 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
