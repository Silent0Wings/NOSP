# nosp_pred_eval (root) -- dragon_res4_cap_holdout_seed1337_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.853003 |
| costRatio (GATE, < 1) | 0.973199 |
| oracleCostRatio | 0.968580 |
| meanEta | 0.422313 |
| medianEta | 0.804612 |
| p10Eta | -0.164811 |
| regressionCount (pred > SAH) | 131 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 715 |
| population b meanEta | 0.704642 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
