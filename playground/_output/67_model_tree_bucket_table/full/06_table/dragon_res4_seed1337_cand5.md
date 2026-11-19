# nosp_pred_eval (tree) -- dragon_res4_seed1337_cand5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 675 |
| etaPooled (GATE) | 0.005548 |
| costRatio (GATE, < 1) | 0.999759 |
| oracleCostRatio | 0.956622 |
| meanEta | -0.058661 |
| medianEta | -0.005959 |
| p10Eta | -0.691078 |
| regressionCount (pred > SAH) | 342 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 675 |
| population b meanEta | -0.058661 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
