# nosp_pred_eval (tree) -- dragon_res4_seed1337_cand2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 766 |
| etaPooled (GATE) | -0.032722 |
| costRatio (GATE, < 1) | 1.001401 |
| oracleCostRatio | 0.957197 |
| meanEta | -0.125673 |
| medianEta | -0.042240 |
| p10Eta | -0.891141 |
| regressionCount (pred > SAH) | 410 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 765 |
| population b meanEta | -0.122937 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
