# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 766 |
| etaPooled (GATE) | -0.219756 |
| costRatio (GATE, < 1) | 1.006921 |
| oracleCostRatio | 0.968508 |
| meanEta | -0.334135 |
| medianEta | -0.214659 |
| p10Eta | -1.055406 |
| regressionCount (pred > SAH) | 521 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 757 |
| population b meanEta | -0.305113 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
