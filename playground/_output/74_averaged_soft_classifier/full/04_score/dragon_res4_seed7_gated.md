# nosp_pred_eval (root) -- dragon_res4_seed7_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.908775 |
| costRatio (GATE, < 1) | 0.971484 |
| oracleCostRatio | 0.968622 |
| meanEta | 0.555609 |
| medianEta | 0.819759 |
| p10Eta | -0.060688 |
| regressionCount (pred > SAH) | 29 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 173 |
| population b meanEta | 0.741377 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
