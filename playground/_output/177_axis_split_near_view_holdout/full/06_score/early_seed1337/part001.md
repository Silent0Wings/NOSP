# nosp_pred_eval (root) -- early_seed1337 part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.729710 |
| costRatio (GATE, < 1) | 0.968937 |
| oracleCostRatio | 0.957432 |
| meanEta | -2.749711 |
| medianEta | 0.674908 |
| p10Eta | -2.097568 |
| regressionCount (pred > SAH) | 100 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 183 |
| population b meanEta | 0.654694 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
