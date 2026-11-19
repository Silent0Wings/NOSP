# nosp_pred_eval (tree) -- dragon_res3_seed42_model

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | 0.016064 |
| costRatio (GATE, < 1) | 0.998815 |
| oracleCostRatio | 0.926224 |
| meanEta | 0.001318 |
| medianEta | 0.109542 |
| p10Eta | -0.487621 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | 0.001318 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
