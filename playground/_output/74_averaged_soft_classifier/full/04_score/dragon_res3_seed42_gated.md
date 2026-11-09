# nosp_pred_eval (root) -- dragon_res3_seed42_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.736951 |
| costRatio (GATE, < 1) | 0.985308 |
| oracleCostRatio | 0.980063 |
| meanEta | 0.311852 |
| medianEta | 0.669844 |
| p10Eta | -0.402746 |
| regressionCount (pred > SAH) | 46 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 160 |
| population b meanEta | 0.575072 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
