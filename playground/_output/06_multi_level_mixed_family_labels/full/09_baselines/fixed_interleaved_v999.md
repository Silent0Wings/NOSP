# nosp_pred_eval (tree) -- interleaved fixed tree of view 999 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -2.499161 |
| costRatio (GATE, < 1) | 1.054229 |
| oracleCostRatio | 0.978301 |
| meanEta | -3.984920 |
| medianEta | -2.311213 |
| p10Eta | -6.813158 |
| regressionCount (pred > SAH) | 738 |
| degenerateCount | 2 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -2.515773 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
