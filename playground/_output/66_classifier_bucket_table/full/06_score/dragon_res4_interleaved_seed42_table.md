# nosp_pred_eval (root) -- dragon_res4_interleaved_seed42_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.854057 |
| costRatio (GATE, < 1) | 0.969381 |
| oracleCostRatio | 0.964149 |
| meanEta | 0.578914 |
| medianEta | 0.782837 |
| p10Eta | -0.045924 |
| regressionCount (pred > SAH) | 70 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 536 |
| population b meanEta | 0.672229 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
