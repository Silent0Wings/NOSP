# nosp_pred_eval (root) -- bunny_interleaved_constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.123042 |
| costRatio (GATE, < 1) | 1.004313 |
| oracleCostRatio | 0.964947 |
| meanEta | 0.051693 |
| medianEta | 0.000000 |
| p10Eta | -0.487247 |
| regressionCount (pred > SAH) | 9 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 14 |
| population b meanEta | -0.139349 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
