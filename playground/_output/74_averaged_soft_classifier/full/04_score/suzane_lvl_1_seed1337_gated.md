# nosp_pred_eval (root) -- suzane_lvl_1_seed1337_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.941093 |
| costRatio (GATE, < 1) | 0.944074 |
| oracleCostRatio | 0.940573 |
| meanEta | 0.117803 |
| medianEta | 0.817166 |
| p10Eta | -0.383775 |
| regressionCount (pred > SAH) | 37 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 185 |
| population b meanEta | 0.701374 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
