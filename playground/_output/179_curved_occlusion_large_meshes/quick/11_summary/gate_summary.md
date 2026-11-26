# Idea 179: curved occlusion field on large meshes, summary (QUICK RUN (wiring and rates only; never a result))

Usable: yes (the A/A control holds and every gate unit is present)

GATE: not evaluated in a quick run (two meshes, one seed; the gate needs the 12 large meshes of a full run).

Plain English; percentages are of the frame. Frame time = every cost inside the timed number (zone test, nearest anchors, blend, coefficients, upload, scoring pass, draw). Holes (wrongly hidden pixels) are reported only.

## Gate: field against the whole-mesh draw, per large mesh (median and 95 % upper end, worst of the seeds)

| large mesh | median | upper end | passes |
|---|---:|---:|---|
| dragon_res3 | 1.2836 | 1.3683 | no |
| dragon_res2 | - | - | no (not measured) |
| dragon_res1 | - | - | no (not measured) |
| T100k_1 | 1.1622 | 1.1676 | no |
| T100k_2 | - | - | no (not measured) |
| T100k_3 | - | - | no (not measured) |
| T250k_1 | - | - | no (not measured) |
| T250k_2 | - | - | no (not measured) |
| T250k_3 | - | - | no (not measured) |
| T500k_1 | - | - | no (not measured) |
| T500k_2 | - | - | no (not measured) |
| T500k_3 | - | - | no (not measured) |

## The stated limitation: small meshes (reported only, never gated)

| small mesh | field / whole median | upper end |
|---|---:|---:|
| bunny | - | - |
| dragon_res4 | - | - |

## Field against winner 145's table on the tier meshes (reported, not gated)

- T100k_1: the table is faster than the field by 12.0 %. The field draws 100.0 % of the triangles with 0.000 % wrong pixels; the table draws 100.0 % with 0.000 %.

## Does the field earn its place? (the plan's three questions)

1. Does it skip more work than the table at the same or fewer holes? See the list above (triangles drawn and wrong pixels, field against table).
2. Does it need less memory or build time than the table? Model sizes and fit times:
   - dragon_res3: atlas 0.24 MB, one_set 0.01 MB, hyper 0.09 MB, mask 0.02 MB; atlas fit 1.0 s on cuda
   - T100k_1: atlas 0.24 MB, one_set 0.01 MB, hyper 0.09 MB, mask 0.04 MB; atlas fit 1.1 s on cuda
3. Does it work where no table exists? The dragons have no table: see their rows in the gate table and the stored_mask rows below.

## A/A control (whole_b against whole, per mesh)

| mesh | ratio | error from 1 | half-width | pairs | within limits |
|---|---:|---:|---:|---:|---|
| T100k_1 | 0.99985 | 0.00015 | 0.00009 | 12 | yes |
| dragon_res3 | 0.99979 | 0.00021 | 0.00034 | 12 | yes |

## Every arm per mesh (frame time, what is drawn, rescorings, holes)

| mesh | arm | frame us | p95 us | vs whole | triangles drawn | rescorings per frame | wrong pixels | fallback frames |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| dragon_res3 | whole | 11.7 | 22.0 | 1.0000 | 100.0 % | 0.000 | 0.000 % | 0 |
| dragon_res3 | whole_b | 11.7 | 22.0 | 1.0000 | 100.0 % | 0.000 | 0.000 % | 0 |
| dragon_res3 | whole_orig | 18.1 | 24.1 | 1.2749 | 100.0 % | 0.000 | 0.000 % | 0 |
| dragon_res3 | whole_mdi | 11.7 | 22.0 | 0.9996 | 100.0 % | 0.000 | 0.000 % | 0 |
| dragon_res3 | field | 16.0 | 26.2 | 1.2836 | 96.5 % | 0.102 | 0.001 % | 0 |
| dragon_res3 | field_compute | 16.7 | 26.8 | 1.3428 | 96.5 % | 0.102 | 0.001 % | 0 |
| dragon_res3 | field_lru | 14.3 | 24.8 | 1.1806 | 96.5 % | 0.064 | 0.001 % | 0 |
| dragon_res3 | field_wide | 13.1 | 23.4 | 1.1113 | 96.6 % | 0.039 | 0.001 % | 0 |
| dragon_res3 | field_nocache | 50.0 | 62.7 | 4.2004 | 96.5 % | 1.000 | 0.001 % | 0 |
| dragon_res3 | field_cpu | 16.1 | 26.0 | 1.3111 | 96.5 % | 0.102 | 0.001 % | 0 |
| dragon_res3 | one_set | 15.8 | 26.2 | 1.2602 | 94.2 % | 0.102 | 0.113 % | 0 |
| dragon_res3 | hyper | 24.0 | 33.6 | 1.8547 | 94.1 % | 0.102 | 0.034 % | 0 |
| dragon_res3 | stored_mask | 11.9 | 24.0 | 1.0234 | 56.7 % | 0.102 | 0.839 % | 0 |
| T100k_1 | whole | 27.1 | 27.7 | 1.0000 | 100.0 % | 0.000 | 0.000 % | 0 |
| T100k_1 | whole_b | 27.1 | 27.7 | 1.0000 | 100.0 % | 0.000 | 0.000 % | 0 |
| T100k_1 | whole_orig | 26.6 | 27.0 | 0.9790 | 100.0 % | 0.000 | 0.000 % | 0 |
| T100k_1 | whole_mdi | 27.1 | 27.7 | 1.0000 | 100.0 % | 0.000 | 0.000 % | 0 |
| T100k_1 | field | 31.4 | 32.4 | 1.1622 | 100.0 % | 0.105 | 0.000 % | 0 |
| T100k_1 | field_compute | 32.1 | 33.0 | 1.1895 | 100.0 % | 0.105 | 0.000 % | 0 |
| T100k_1 | field_lru | 29.8 | 32.1 | 1.0962 | 100.0 % | 0.065 | 0.000 % | 0 |
| T100k_1 | field_wide | 28.6 | 29.9 | 1.0490 | 100.0 % | 0.038 | 0.000 % | 0 |
| T100k_1 | field_nocache | 65.2 | 67.6 | 2.4019 | 100.0 % | 1.000 | 0.000 % | 0 |
| T100k_1 | field_cpu | 33.5 | 34.8 | 1.2405 | 100.0 % | 0.105 | 0.000 % | 0 |
| T100k_1 | one_set | 31.1 | 32.3 | 1.1541 | 99.6 % | 0.105 | 0.117 % | 0 |
| T100k_1 | hyper | 38.8 | 42.2 | 1.4281 | 93.7 % | 0.105 | 0.175 % | 0 |
| T100k_1 | stored_mask | 12.8 | 13.0 | 0.4688 | 30.4 % | 0.105 | 0.561 % | 0 |
| T100k_1 | table145 | 27.6 | 27.9 | 1.0186 | 100.0 % | 0.000 | 0.000 % | 0 |

## Baseline check

The baseline draws the triangles in unit order (the order every field arm uses). `whole_orig` draws the OBJ's own order. WARNING: the OBJ order is more than 1 % faster on T100k_1: read the gate against `whole_orig` there too.

`whole_mdi` draws the whole mesh through the field's submission path (one indirect command per unit, nothing skipped): dragon_res3 0.9996, T100k_1 1.0000 of `whole` (1 = the path itself costs nothing; the gate's baseline stays the one draw call).

## Headroom (no timing; per-view curved fit, planar cut and stored mask at the same hide budget, held-out medians)

| mesh | curved skipped | planar skipped | curved minus planar (points) | stored mask skipped | curved at the mask's holes |
|---|---:|---:|---:|---:|---:|
| dragon_res3 | 33.1 % | 10.2 % | 26.0 | 37.6 % | 36.6 % |
| T100k_1 | 7.4 % | 2.9 % | 4.6 | 68.7 % | 27.7 % |

## Models on the held-out views (first seed; skipped share of the facing units, hidden pixels, blend against exact)

| mesh | model | threshold | skipped | hidden pixels (median) | AUC |
|---|---|---:|---:|---:|---:|
| dragon_res3 | atlas | -4.778 | 2.5 % | 0.000 % | 0.885 |
| dragon_res3 | one_set | -0.448 | 4.7 % | 0.114 % | 0.803 |
| dragon_res3 | hyper | -1.869 | 4.3 % | 0.000 % | 0.947 |
| dragon_res3 | mask | - | 36.8 % | 0.446 % | - |
| dragon_res3 | (exact per-view fits) | - | 33.1 % | - | - |
| T100k_1 | atlas | -4.256 | 0.0 % | 0.000 % | 0.840 |
| T100k_1 | one_set | -1.159 | 0.1 % | 0.000 % | 0.804 |
| T100k_1 | hyper | -1.222 | 3.3 % | 0.076 % | 0.913 |
| T100k_1 | mask | - | 68.2 % | 0.515 % | - |
| T100k_1 | (exact per-view fits) | - | 7.4 % | - | - |

## The cost of one rescoring (probe, smallest D)

| mesh | D | one rescoring us | whole mesh us | zone cache hit rate |
|---|---:|---:|---:|---:|
| dragon_res3 | 256 | 38.3 | 11.6 | 90 % |
| T100k_1 | 256 | 38.4 | 27.1 | 89 % |

## Notes

- Training device: cuda (NVIDIA GeForce RTX 3080 Laptop GPU). No CPU training.
- Scoring device: a GPU pass (FP16 table; configs/field.yaml score_pass: vertex; the coefficients travel as a uniform array); the hyper model's network also runs on the GPU. `field_compute` is the same pass as a compute dispatch; `field_cpu` is the reported arm that shows the cost of scoring on the CPU.
- Arms marked first-seed in configs/field.yaml are reported only and timed on the first seed; the gate's arms (whole, whole_b, field) and the two lookups (stored_mask, table145) are timed on every seed.
- Wrong pixels: pixels whose depth differs from the whole mesh's picture, at sampled frames of the stats pass (untimed).
- Pictures: pictures/ (every arm, three fixed views per mesh). A result counts only after they are read and confirmed.
