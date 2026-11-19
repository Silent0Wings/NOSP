# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand12

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 182 |
| etaPooled (GATE) | -0.266417 |
| costRatio (GATE, < 1) | 1.009665 |
| oracleCostRatio | 0.963722 |
| meanEta | -0.390639 |
| medianEta | -0.266907 |
| p10Eta | -1.177495 |
| regressionCount (pred > SAH) | 127 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 179 |
| population b meanEta | -0.356513 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
