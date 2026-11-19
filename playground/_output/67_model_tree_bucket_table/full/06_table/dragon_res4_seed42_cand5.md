# nosp_pred_eval (tree) -- dragon_res4_seed42_cand5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 675 |
| etaPooled (GATE) | 0.121672 |
| costRatio (GATE, < 1) | 0.994722 |
| oracleCostRatio | 0.956622 |
| meanEta | 0.097745 |
| medianEta | 0.153929 |
| p10Eta | -0.503261 |
| regressionCount (pred > SAH) | 235 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 675 |
| population b meanEta | 0.097745 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
