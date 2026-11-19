# nosp_pred_eval (root) -- dragon_res4_interleaved_seed1337_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.902905 |
| costRatio (GATE, < 1) | 0.967630 |
| oracleCostRatio | 0.964149 |
| meanEta | 0.607271 |
| medianEta | 0.830992 |
| p10Eta | 0.009727 |
| regressionCount (pred > SAH) | 57 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 536 |
| population b meanEta | 0.735893 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
