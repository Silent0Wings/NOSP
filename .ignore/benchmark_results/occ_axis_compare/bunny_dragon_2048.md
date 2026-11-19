# View-aligned cut against world-axis cuts

Written by `nosp_occ_axis_compare`.

2048 seeded orbit views per mesh (seed 1337), ID buffer 512 x 512, pixel budget B = 0.0025. S_ff: share of front-facing frustum survivors skipped. P: share of covered pixels lost.

## bunny (4968 triangles, 2048 views rendered)

| Cut | Feasible | Median S_ff | P10 S_ff | P90 S_ff | Median P | P95 P | P99 P |
|---|---|---|---|---|---|---|---|
| view-aligned (camera forward) | 2042 of 2048 | 0.0396 | 0.0090 | 0.1002 | 0.00239 | 0.00249 | 0.00250 |
| best axis per view | 2048 of 2048 | 0.0286 | 0.0128 | 0.0725 | 0.00240 | 0.00249 | 0.00250 |
| best fixed axis (+X) | 2028 of 2048 | 0.0087 | 0.0012 | 0.0175 | 0.00235 | 0.00249 | 0.00250 |

View-aligned minus best axis per view, S_ff: median 0.0049, P10 -0.0144, P90 0.0441; view-aligned higher on 1219 of 2048 views.

## dragon_res4 (11102 triangles, 2048 views rendered)

| Cut | Feasible | Median S_ff | P10 S_ff | P90 S_ff | Median P | P95 P | P99 P |
|---|---|---|---|---|---|---|---|
| view-aligned (camera forward) | 2048 of 2048 | 0.0340 | 0.0083 | 0.1277 | 0.00243 | 0.00249 | 0.00250 |
| best axis per view | 2048 of 2048 | 0.0217 | 0.0093 | 0.0810 | 0.00242 | 0.00249 | 0.00250 |
| best fixed axis (+Y) | 2048 of 2048 | 0.0134 | 0.0015 | 0.0202 | 0.00241 | 0.00249 | 0.00250 |

View-aligned minus best axis per view, S_ff: median 0.0070, P10 -0.0236, P90 0.0571; view-aligned higher on 1308 of 2048 views.

