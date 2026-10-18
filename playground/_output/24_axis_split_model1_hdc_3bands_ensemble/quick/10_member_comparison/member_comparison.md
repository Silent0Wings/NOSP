# Ensemble vs its members (diagnostic; the verdict is decided by the summary stage)

| ensemble | split | ensemble pooled eta | member pooled eta (seed: eta) | members passing |
|---|---|---:|---|---:|
| E1 | interleaved | -0.2723 | 1001: -0.0536, 1002: -0.3860, 1003: -0.1705, 1004: -0.7711 | 0/4 |
| E1 | cap_holdout | -0.9160 | 1001: -0.3741, 1002: -1.0731, 1003: -0.8772, 1004: -1.2858 | 0/4 |

Single members: interleaved passes 0/4, cap_holdout > 0.514 on 0/4.
