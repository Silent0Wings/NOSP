# nosp_pred_eval (root) -- bunny_interleaved_seed7_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -1.576425 |
| costRatio (GATE, < 1) | 1.055258 |
| oracleCostRatio | 0.964947 |
| meanEta | -1.991967 |
| medianEta | -0.766380 |
| p10Eta | -2.953576 |
| regressionCount (pred > SAH) | 14 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 14 |
| population b meanEta | -1.093762 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
