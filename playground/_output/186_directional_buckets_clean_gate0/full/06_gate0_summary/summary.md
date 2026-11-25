# idea 186 clean Gate 0 (full run)

Pooled P_E ray-composite improvement over static SAH, ratio of sums over (scene, face) rows.
Only arm G is gated (5 %). The other rows are reported and never decide.

| arm | pooled P_E | worst scene | best scene | overfit P_B | overfit P_S | overfit P_E | rows |
|---|---:|---:|---:|---:|---:|---:|---:|
| G | 3.149 % | 2.394 % | 4.391 % | 3.462 % | 3.277 % | 3.149 % | 42 |
| R1 | 2.169 % | 0.304 % | 2.988 % | 4.050 % | 2.379 % | 2.169 % | 42 |
| R2 | 3.305 % | 2.346 % | 4.262 % | 4.072 % | 3.471 % | 3.305 % | 42 |
| C_LEAF | 0.042 % | 0.000 % | 0.253 % | 0.043 % | 0.042 % | 0.042 % | 42 |
| C_ALL | 0.629 % | 0.000 % | 1.274 % | 0.747 % | 0.666 % | 0.629 % | 42 |

R0 (idea 34 as recorded, read only): 1.050 %.
Builder share (G minus R1): 0.980 %.
Selection share (R1 minus R0): 1.119 %.

Under arm G, cold regions are split down to the leaf size even where SAH would stop.

## Time by part (wall time on 7 scene threads, reported only; no network, so no inference rows)

| part | G seconds (share) | R1 seconds (share) | R2 seconds (share) | C_LEAF seconds (share) | C_ALL seconds (share) |
|---|---:|---:|---:|---:|---:|
| scene assembly | 0.4 (0.0 %) | 0.4 (0.0 %) | 0.4 (0.0 %) | 0.4 (0.1 %) | 0.4 (0.0 %) |
| pose generation P_B | 0.4 (0.0 %) | 0.4 (0.0 %) | 0.4 (0.0 %) | 0.4 (0.1 %) | 0.4 (0.0 %) |
| pose generation P_S | 0.4 (0.0 %) | 0.4 (0.0 %) | 0.4 (0.0 %) | 0.4 (0.1 %) | 0.4 (0.0 %) |
| pose generation P_E | 6.3 (0.1 %) | 4.9 (0.1 %) | 5.5 (0.1 %) | 4.8 (1.6 %) | 4.8 (0.4 %) |
| static build | 0.6 (0.0 %) | 0.5 (0.0 %) | 0.6 (0.0 %) | 0.6 (0.2 %) | 0.5 (0.0 %) |
| static scoring | 128.0 (3.0 %) | 122.6 (3.1 %) | 121.9 (2.8 %) | 119.2 (40.5 %) | 123.6 (10.7 %) |
| candidate tree builds | 2765.4 (65.8 %) | 2586.8 (65.4 %) | 2997.1 (67.6 %) | 1.3 (0.4 %) | 583.8 (50.4 %) |
| candidate scoring on P_S | 1143.5 (27.2 %) | 1084.5 (27.4 %) | 1145.5 (25.9 %) | 53.7 (18.2 %) | 284.4 (24.5 %) |
| winner rebuild | 44.9 (1.1 %) | 40.8 (1.0 %) | 49.0 (1.1 %) | 0.0 (0.0 %) | 44.3 (3.8 %) |
| final scoring on P_B and P_S | 33.1 (0.8 %) | 33.5 (0.8 %) | 32.8 (0.7 %) | 34.2 (11.6 %) | 34.7 (3.0 %) |
| final scoring on P_E | 78.2 (1.9 %) | 79.3 (2.0 %) | 76.9 (1.7 %) | 79.4 (26.9 %) | 81.1 (7.0 %) |
| parity check | 0.5 (0.0 %) | 0.5 (0.0 %) | 0.5 (0.0 %) | 0.4 (0.1 %) | 0.5 (0.0 %) |
| total | 4201.7 | 3954.5 | 4430.9 | 294.8 | 1158.8 |

Stage wall times (this flow's own timer, seconds): build 2.3, build_check 0.0, self_check 575.9, collect_gate_arm 788.3, collect_reported_arms 1966.8.

The largest part of arm G is candidate tree builds (65.8 % of its total).

## What this does not say

- Counted work only: no millisecond gate, and memory is not measured here.
- Nothing is trained. A pass says nothing about idea 34's model stages.
- C_ALL picks its tree from the 15 Stage A candidates on the summed P_S cost; it is a control, not a tuned tree.
