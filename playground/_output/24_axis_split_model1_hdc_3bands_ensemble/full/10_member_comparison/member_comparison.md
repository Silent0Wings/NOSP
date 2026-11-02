# Ensemble vs its members (diagnostic; the verdict is decided by the summary stage)

| ensemble | split | ensemble pooled eta | member pooled eta (seed: eta) | members passing |
|---|---|---:|---|---:|
| E1 | interleaved | 0.8747 | 1001: 0.8535, 1002: 0.8499, 1003: 0.8829, 1004: 0.8749 | 3/4 |
| E1 | cap_holdout | 0.7403 | 1001: 0.8204, 1002: 0.7487, 1003: 0.6806, 1004: 0.7624 | 4/4 |
| E2 | interleaved | 0.8879 | 1005: 0.8563, 1006: 0.8608, 1007: 0.8811, 1008: 0.8598 | 4/4 |
| E2 | cap_holdout | 0.7138 | 1005: 0.6638, 1006: 0.6410, 1007: 0.8249, 1008: 0.7470 | 4/4 |
| E3 | interleaved | 0.8559 | 1009: 0.9024, 1010: 0.8238, 1011: 0.8565, 1012: 0.8609 | 3/4 |
| E3 | cap_holdout | 0.7671 | 1009: 0.8393, 1010: 0.7675, 1011: 0.7085, 1012: 0.8115 | 4/4 |
| E4 | interleaved | 0.8879 | 1013: 0.8776, 1014: 0.8746, 1015: 0.8922, 1016: 0.8612 | 4/4 |
| E4 | cap_holdout | 0.6308 | 1013: 0.8291, 1014: 0.4438, 1015: 0.7156, 1016: 0.7216 | 3/4 |

Single members: interleaved passes 14/16, cap_holdout > 0.514 on 15/16.
