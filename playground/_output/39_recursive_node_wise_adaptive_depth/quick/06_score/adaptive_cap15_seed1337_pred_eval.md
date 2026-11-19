# nosp_pred_eval (tree) -- adaptive_cap15_seed1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 4 |
| etaPooled (GATE) | -0.057263 |
| costRatio (GATE, < 1) | 1.003232 |
| oracleCostRatio | 0.943562 |
| meanEta | -0.074275 |
| medianEta | 0.000000 |
| p10Eta | -0.207971 |
| regressionCount (pred > SAH) | 1 |
| degenerateCount | 3 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 4 |
| population b meanEta | -0.074275 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
