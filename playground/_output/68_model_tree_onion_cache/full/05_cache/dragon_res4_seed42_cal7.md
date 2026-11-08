# nosp_pred_eval (tree) -- dragon_res4_seed42_cal7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | 0.076980 |
| costRatio (GATE, < 1) | 0.996780 |
| oracleCostRatio | 0.958176 |
| meanEta | 0.037493 |
| medianEta | 0.098724 |
| p10Eta | -0.468305 |
| regressionCount (pred > SAH) | 46 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | 0.050103 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
