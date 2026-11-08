# nosp_pred_eval (root) -- bunny_interleaved_seed1337_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 648 |
| etaPooled (GATE) | 0.734772 |
| costRatio (GATE, < 1) | 0.989161 |
| oracleCostRatio | 0.985248 |
| meanEta | -0.058235 |
| medianEta | 0.396780 |
| p10Eta | -0.995094 |
| regressionCount (pred > SAH) | 233 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 330 |
| population b meanEta | 0.479822 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
