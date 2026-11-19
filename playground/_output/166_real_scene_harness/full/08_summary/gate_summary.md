# Idea 166: real scene harness, measurement summary

MEASUREMENT ONLY. This idea decides nothing about a winner. The decision is the timing's usability.

## Ratios against draw_all (frame time, 95 % bootstrap range over paths)

| size | arm | ratio | range | frame us | objects drawn | triangles drawn | paths |
|---|---|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 1.0000 | 1.0000 .. 1.0000 | 216.8 | 10.00 | 2258560 | 9 |
| S10 | obj_frustum | 0.6021 | 0.5239 .. 0.6752 | 132.3 | 4.93 | 1181598 | 9 |
| S10 | obj_frustum_pyr | 0.9044 | 0.8442 .. 0.9604 | 197.2 | 4.93 | 1181598 | 9 |
| S10 | obj_frustum_pyr_b | 0.9039 | 0.8444 .. 0.9587 | 197.1 | 4.93 | 1181598 | 9 |
| S40 | draw_all | 1.0000 | 1.0000 .. 1.0000 | 884.8 | 40.00 | 9174380 | 9 |
| S40 | obj_frustum | 0.5352 | 0.4571 .. 0.6080 | 477.1 | 16.84 | 3957202 | 9 |
| S40 | obj_frustum_pyr | 0.6070 | 0.5283 .. 0.6815 | 540.7 | 16.84 | 3957202 | 9 |
| S40 | obj_frustum_pyr_b | 0.6066 | 0.5269 .. 0.6813 | 540.3 | 16.84 | 3957202 | 9 |
| S160 | draw_all | 1.0000 | 1.0000 .. 1.0000 | 3419.9 | 160.00 | 38146900 | 9 |
| S160 | obj_frustum | 0.3517 | 0.2696 .. 0.4348 | 1222.4 | 45.45 | 11060126 | 9 |
| S160 | obj_frustum_pyr | 0.3720 | 0.2888 .. 0.4555 | 1291.7 | 45.45 | 11060126 | 9 |
| S160 | obj_frustum_pyr_b | 0.3715 | 0.2877 .. 0.4536 | 1290.1 | 45.45 | 11060126 | 9 |

## A/A control (obj_frustum_pyr_b against obj_frustum_pyr)

| size | ratio | error from 1 | half-width | paths |
|---|---:|---:|---:|---:|
| S10 | 0.99927 | 0.00073 | 0.00271 | 9 |
| S40 | 0.99933 | 0.00067 | 0.00151 | 9 |
| S160 | 0.99871 | 0.00129 | 0.00185 | 9 |

## Strongest baseline per size (lowest mean frame time of the three)

- S10: obj_frustum
- S40: obj_frustum
- S160: obj_frustum

## Share of objects removed

- S10: by the frustum 50.7 %; by the pyramid (of the frustum's kept) 0.0 %
- S40: by the frustum 57.9 %; by the pyramid (of the frustum's kept) 0.0 %
- S160: by the frustum 71.6 %; by the pyramid (of the frustum's kept) 0.0 %

## Wrongly dropped by the pyramid arm (reference: an untimed render, reported only)

- S10: 0 object-frames of 11401 visible (0.000 %)
- S40: 0 object-frames of 41335 visible (0.000 %)
- S160: 0 object-frames of 116719 visible (0.000 %)

## Rows missing

- none

## Notes

- Measurement only: no method is passed or failed.
- The pyramid arms use the previous frame's depth (not reprojected); wrongly dropped counts are the report of that.
- Quick runs time one size with few paths: wiring, the A/A control and the estimate only, never a result.
