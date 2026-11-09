# nosp_pred_eval (root) -- dragon_res3_seed1337_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.757841 |
| costRatio (GATE, < 1) | 0.984891 |
| oracleCostRatio | 0.980063 |
| meanEta | 0.253790 |
| medianEta | 0.562443 |
| p10Eta | -0.504468 |
| regressionCount (pred > SAH) | 49 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 160 |
| population b meanEta | 0.553662 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
