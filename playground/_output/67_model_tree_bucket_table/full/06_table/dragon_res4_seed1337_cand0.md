# nosp_pred_eval (tree) -- dragon_res4_seed1337_cand0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 768 |
| etaPooled (GATE) | -0.037035 |
| costRatio (GATE, < 1) | 1.001585 |
| oracleCostRatio | 0.957213 |
| meanEta | -0.130519 |
| medianEta | -0.089815 |
| p10Eta | -0.792731 |
| regressionCount (pred > SAH) | 434 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 767 |
| population b meanEta | -0.126592 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
