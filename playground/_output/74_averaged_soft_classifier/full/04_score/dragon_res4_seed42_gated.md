# nosp_pred_eval (root) -- dragon_res4_seed42_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.850861 |
| costRatio (GATE, < 1) | 0.973302 |
| oracleCostRatio | 0.968622 |
| meanEta | 0.410357 |
| medianEta | 0.783581 |
| p10Eta | -0.309181 |
| regressionCount (pred > SAH) | 33 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 173 |
| population b meanEta | 0.705033 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
