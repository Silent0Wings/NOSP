# Ensemble vs its members (diagnostic; the verdict is decided by the summary stage)

| ensemble | split | ensemble pooled eta | member pooled eta (seed: eta) | members passing |
|---|---|---:|---|---:|
| E1 | interleaved | 0.8740 | 1001: 0.8983, 1002: 0.8791, 1003: 0.8708, 1004: 0.8894 | 4/4 |
| E1 | cap_holdout | 0.5316 | 1001: 0.8908, 1002: 0.6518, 1003: 0.2236, 1004: 0.6822 | 3/4 |
| E2 | interleaved | 0.8779 | 1005: 0.8710, 1006: 0.8591, 1007: 0.8626, 1008: 0.8921 | 4/4 |
| E2 | cap_holdout | 0.6325 | 1005: 0.6159, 1006: 0.5268, 1007: 0.6949, 1008: 0.7476 | 4/4 |
| E3 | interleaved | 0.8921 | 1009: 0.8721, 1010: 0.8827, 1011: 0.8895, 1012: 0.8808 | 4/4 |
| E3 | cap_holdout | 0.8042 | 1009: 0.8463, 1010: 0.8626, 1011: 0.7327, 1012: 0.8558 | 4/4 |
| E4 | interleaved | 0.8840 | 1013: 0.8482, 1014: 0.8833, 1015: 0.8572, 1016: 0.8703 | 3/4 |
| E4 | cap_holdout | 0.3898 | 1013: 0.7567, 1014: 0.6925, 1015: 0.6137, 1016: -inf | 3/4 |

Single members: interleaved passes 15/16, cap_holdout > 0.514 on 14/16.
