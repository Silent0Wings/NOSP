# nosp_pred_eval (root) -- bunny_interleaved_seed1337_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.105655 |
| costRatio (GATE, < 1) | 1.003704 |
| oracleCostRatio | 0.964947 |
| meanEta | 0.029150 |
| medianEta | 0.000000 |
| p10Eta | -0.149558 |
| regressionCount (pred > SAH) | 4 |
| degenerateCount | 12 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 14 |
| population b meanEta | -0.105378 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
