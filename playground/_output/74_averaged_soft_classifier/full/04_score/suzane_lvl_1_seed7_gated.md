# nosp_pred_eval (root) -- suzane_lvl_1_seed7_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.900325 |
| costRatio (GATE, < 1) | 0.946497 |
| oracleCostRatio | 0.940573 |
| meanEta | 0.147752 |
| medianEta | 0.852418 |
| p10Eta | -0.205171 |
| regressionCount (pred > SAH) | 32 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 185 |
| population b meanEta | 0.741342 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
