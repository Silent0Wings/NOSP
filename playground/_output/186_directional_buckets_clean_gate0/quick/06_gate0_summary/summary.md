# idea 186 clean Gate 0 (quick run)

Pooled P_E ray-composite improvement over static SAH, ratio of sums over (scene, face) rows.
Only arm G is gated (5 %). The other rows are reported and never decide.

| arm | pooled P_E | worst scene | best scene | overfit P_B | overfit P_S | overfit P_E | rows |
|---|---:|---:|---:|---:|---:|---:|---:|
| G | 2.849 % | 2.276 % | 3.205 % | 2.841 % | 2.510 % | 2.849 % | 12 |
| R1 | 1.654 % | 1.471 % | 1.949 % | 1.674 % | 1.380 % | 1.654 % | 12 |
| R2 | 3.560 % | 3.305 % | 3.718 % | 3.587 % | 2.460 % | 3.560 % | 12 |
| C_LEAF | 0.000 % | 0.000 % | 0.000 % | 0.000 % | 0.000 % | 0.000 % | 12 |
| C_ALL | 0.447 % | 0.120 % | 0.976 % | 0.438 % | 0.260 % | 0.447 % | 12 |

R0 (idea 34 as recorded, read only): 1.050 %.
Builder share (G minus R1): 1.196 %.
Selection share (R1 minus R0): 0.603 %.

Under arm G, cold regions are split down to the leaf size even where SAH would stop.

## Time by part (wall time on 7 scene threads, reported only; no network, so no inference rows)

| part | G seconds (share) | R1 seconds (share) | R2 seconds (share) | C_LEAF seconds (share) | C_ALL seconds (share) |
|---|---:|---:|---:|---:|---:|
| scene assembly | 0.1 (0.0 %) | 0.1 (0.1 %) | 0.1 (0.0 %) | 0.1 (1.2 %) | 0.1 (0.3 %) |
| pose generation P_B | 0.0 (0.0 %) | 0.0 (0.0 %) | 0.0 (0.0 %) | 0.0 (0.1 %) | 0.0 (0.0 %) |
| pose generation P_S | 0.0 (0.0 %) | 0.0 (0.0 %) | 0.0 (0.0 %) | 0.0 (0.1 %) | 0.0 (0.0 %) |
| pose generation P_E | 0.0 (0.0 %) | 0.0 (0.0 %) | 0.0 (0.0 %) | 0.0 (0.1 %) | 0.0 (0.0 %) |
| static build | 0.1 (0.1 %) | 0.1 (0.1 %) | 0.1 (0.1 %) | 0.1 (1.4 %) | 0.1 (0.3 %) |
| static scoring | 1.8 (1.2 %) | 1.8 (1.4 %) | 2.2 (1.4 %) | 1.9 (31.0 %) | 1.9 (7.8 %) |
| candidate tree builds | 103.2 (69.0 %) | 81.9 (64.4 %) | 107.7 (69.5 %) | 0.2 (3.8 %) | 10.4 (42.2 %) |
| candidate scoring on P_S | 40.8 (27.3 %) | 39.6 (31.1 %) | 41.4 (26.7 %) | 1.9 (31.0 %) | 9.5 (38.4 %) |
| winner rebuild | 1.5 (1.0 %) | 1.1 (0.9 %) | 1.6 (1.0 %) | 0.0 (0.0 %) | 0.8 (3.3 %) |
| final scoring on P_B and P_S | 1.2 (0.8 %) | 1.6 (1.3 %) | 1.2 (0.8 %) | 1.3 (21.0 %) | 1.2 (4.9 %) |
| final scoring on P_E | 0.6 (0.4 %) | 0.9 (0.7 %) | 0.6 (0.4 %) | 0.6 (10.2 %) | 0.6 (2.5 %) |
| parity check | 0.0 (0.0 %) | 0.0 (0.0 %) | 0.0 (0.0 %) | 0.0 (0.0 %) | 0.0 (0.0 %) |
| total | 149.4 | 127.2 | 154.9 | 6.0 | 24.7 |

Stage wall times (this flow's own timer, seconds): build 2.1, build_check 0.0, self_check 577.2, collect_gate_arm 133.7, collect_reported_arms 278.5.

The largest part of arm G is candidate tree builds (69.0 % of its total).

## What this does not say

- Counted work only: no millisecond gate, and memory is not measured here.
- Nothing is trained. A pass says nothing about idea 34's model stages.
- C_ALL picks its tree from the 15 Stage A candidates on the summed P_S cost; it is a control, not a tuned tree.
