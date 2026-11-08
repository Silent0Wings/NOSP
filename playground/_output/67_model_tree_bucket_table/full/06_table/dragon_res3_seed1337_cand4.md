# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand4

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 730 |
| etaPooled (GATE) | -0.234247 |
| costRatio (GATE, < 1) | 1.007438 |
| oracleCostRatio | 0.968246 |
| meanEta | -0.348957 |
| medianEta | -0.265067 |
| p10Eta | -1.111666 |
| regressionCount (pred > SAH) | 496 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 722 |
| population b meanEta | -0.322985 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
