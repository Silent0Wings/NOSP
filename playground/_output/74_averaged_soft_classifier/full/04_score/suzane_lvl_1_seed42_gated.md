# nosp_pred_eval (root) -- suzane_lvl_1_seed42_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.933412 |
| costRatio (GATE, < 1) | 0.944530 |
| oracleCostRatio | 0.940573 |
| meanEta | 0.171092 |
| medianEta | 0.856943 |
| p10Eta | -0.479976 |
| regressionCount (pred > SAH) | 35 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 185 |
| population b meanEta | 0.735208 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
