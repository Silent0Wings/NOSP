# nosp_pred_eval (root) -- bunny_seed1337_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.403398 |
| costRatio (GATE, < 1) | 0.994581 |
| oracleCostRatio | 0.986567 |
| meanEta | 0.149423 |
| medianEta | 0.133268 |
| p10Eta | -0.398960 |
| regressionCount (pred > SAH) | 85 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 131 |
| population b meanEta | 0.271446 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
