# nosp_pred_eval (root) -- dragon_res4_cap_holdout_seed1337_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.225627 |
| costRatio (GATE, < 1) | 1.008638 |
| oracleCostRatio | 0.961717 |
| meanEta | -0.173805 |
| medianEta | 0.000000 |
| p10Eta | -1.157639 |
| regressionCount (pred > SAH) | 8 |
| degenerateCount | 2 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 14 |
| population b meanEta | -0.069618 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
