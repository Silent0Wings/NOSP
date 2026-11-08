# nosp_pred_eval (tree) -- dragon_res3_seed7_model

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.163198 |
| costRatio (GATE, < 1) | 1.012040 |
| oracleCostRatio | 0.926224 |
| meanEta | -0.211366 |
| medianEta | -0.379789 |
| p10Eta | -0.580998 |
| regressionCount (pred > SAH) | 4 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.211366 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
