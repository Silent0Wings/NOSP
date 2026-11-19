# Idea 166: real scene harness, measurement summary

MEASUREMENT ONLY. This idea decides nothing about a winner. The decision is the timing's usability.

## Ratios against draw_all (frame time, 95 % bootstrap range over paths)

| size | arm | ratio | range | frame us | objects drawn | triangles drawn | paths |
|---|---|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 1.0000 | 1.0000 .. 1.0000 | 184.0 | 10.00 | 2258560 | 2 |
| S10 | obj_frustum | 0.1468 | 0.0009 .. 0.2927 | 28.1 | 1.30 | 248180 | 2 |
| S10 | obj_frustum_pyr | 2.8730 | 2.7841 .. 2.9619 | 529.3 | 1.30 | 248180 | 2 |
| S10 | obj_frustum_pyr_b | 2.8517 | 2.7633 .. 2.9401 | 525.3 | 1.30 | 248180 | 2 |

## A/A control (obj_frustum_pyr_b against obj_frustum_pyr)

| size | ratio | error from 1 | half-width | paths |
|---|---:|---:|---:|---:|
| S10 | 0.99258 | 0.00742 | 0.00005 | 2 |

## Strongest baseline per size (lowest mean frame time of the three)

- S10: obj_frustum

## Share of objects removed

- S10: by the frustum 87.0 %; by the pyramid (of the frustum's kept) 0.0 %

## Wrongly dropped by the pyramid arm (reference: an untimed render, reported only)

- S10: 0 object-frames of 1030 visible (0.000 %)

## Rows missing

- none

## Notes

- Measurement only: no method is passed or failed.
- The pyramid arms use the previous frame's depth (not reprojected); wrongly dropped counts are the report of that.
- Quick runs time one size with few paths: wiring, the A/A control and the estimate only, never a result.
