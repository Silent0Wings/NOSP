# Idea 37 summary (quick run): per-instance view bucket

**Verdict:** not stated. A quick run is a smoke test of the wiring (rule 5), never a result.

Gate: PASS when, on the held-out scenes H01 to H06, per-instance camera-selected variants with hysteresis (E1) reduce the mean composite ray cost versus one static SAH tree shared by all instances (E0) by at least 5 % pooled over the six scenes and versus the best single variant shared by all instances (C1) by at least 1 % pooled over the six scenes, and on every held-out scene E1's mean composite ray cost and mean culling cost are each no more than 1 % worse than E0.

A flip performs no box or triangle test and adds nothing to the count; every frame served by a non-ideal variant pays its measured extra tests. Draw time and early-Z are neither measured nor claimed.

## Gated scenes (mean over path frames)

| scene | E1 C_ray | E0 C_ray | C1 C_ray | E1 vs E0 ray | E1 vs E0 cull | row meets every criterion |
|---|---:|---:|---:|---:|---:|---|
| H01 | 1035.2 | 981.2 | 1028.3 | +5.50 % | -24.54 % | no |

Pooled ray reduction (ratio of sums): E1 vs E0 -5.50 % (gate needs >= 5 %); E1 vs C1 -0.67 % (gate needs >= 1 %); E1 vs C2 -1.05 %.

## All entrants (mean over path frames)

| scene | entrant | role | C_ray | top level | local level | C_cull | top level | local level | flips per instance frame | groups per frame |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H01 | E0 | gate baseline: one static SAH tree | 981.2 | 743.4 | 237.8 | 40201.5 | 21.0 | 40180.5 | n/a | n/a |
| H01 | E1 | gated entrant: camera direction + hysteresis | 1035.2 | 743.4 | 291.8 | 30335.5 | 21.0 | 30314.5 | 0.05469 | 7.88 |
| H01 | E2 | reported: camera direction + keep cone | 1040.0 | 743.4 | 296.6 | 30345.4 | 21.0 | 30324.4 | 0.04688 | 8.00 |
| H01 | E3 | reported: camera direction, nearest | 1040.0 | 743.4 | 296.6 | 30335.5 | 21.0 | 30314.5 | 0.05469 | 8.12 |
| H01 | E4 | reported: per-ray nearest (ray only) | 1040.0 | 743.4 | 296.6 | n/a | n/a | n/a | n/a | n/a |
| H01 | C1 | gated control: best single variant | 1028.3 | 743.4 | 284.9 | 30659.6 | 21.0 | 30638.6 | 0.00000 | 1.00 |
| H01 | C2 | reported control: random fixed variant | 1046.2 | 743.4 | 302.8 | 30419.2 | 21.0 | 30398.2 | 0.00000 | 6.00 |

## Selection time (ms per frame; wall clock, reported, never gated)

| scene | E1 | E2 | E3 | C1 | C2 |
|---|---:|---:|---:|---:|---:|
| H01 | 0.0011 | 0.0010 | 0.0012 | 0.0002 | 0.0001 |

## Memory (bytes, from measured sizes)

| scene | instances | bucket (12 trees) | one tree | N x one tree | instances | top-level tree |
|---|---:|---:|---:|---:|---:|---:|
| H01 | 16 | 794224 | 150472 | 2407552 | 3456 | 504 |

## Variant histogram of E1 (instance-frames per variant)

| scene | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H01 | 23 | 42 | 12 | 8 | 6 | 3 | 0 | 16 | 8 | 2 | 0 | 8 |

## View table per mesh (mesh-only directions, reported only)

| mesh | ceiling gain | nearest gain | best-single gain | nearest regret | gain at normal | gain at cell edge | antipodal diff | antipodal regret | best single |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | -16.52 % | -19.99 % | -20.55 % | +2.96 % | +22.04 % | -22.57 % | +4.98 % | +6.13 % | 4 |

A near-zero ceiling means the mesh has no view dependence to exploit, whatever the selection rule. Antipodal numbers say whether 6 stored trees might serve 12 cells.

## Parity

- two-level oracle: ray 1792/1792, cull 210/210
- oracle ray hits per scene (the check is not vacuous): H01 6

- bunny bucket: ray 2304/2304 (133 oracle hits), cull 72/72, 0 refused candidates

## Review notes

- none

