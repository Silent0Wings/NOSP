# Idea 166: real scene harness, measurement summary

MEASUREMENT ONLY. This idea decides nothing about a winner. The decision is the timing's usability.

## Ratios against draw_all (frame time, 95 % bootstrap range over paths)

| size | arm | ratio | range | frame us | objects drawn | triangles drawn | paths |
|---|---|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 1.0000 | 1.0000 .. 1.0000 | 219.0 | 10.00 | 2258560 | 6 |
| S10 | obj_frustum | 0.5883 | 0.4904 .. 0.6812 | 130.4 | 4.91 | 1157368 | 6 |
| S10 | obj_frustum_pyr | 0.8898 | 0.8118 .. 0.9667 | 196.0 | 4.91 | 1157368 | 6 |
| S10 | obj_frustum_pyr_b | 0.8884 | 0.8083 .. 0.9651 | 195.7 | 4.91 | 1157368 | 6 |

## A/A control (obj_frustum_pyr_b against obj_frustum_pyr)

| size | ratio | error from 1 | half-width | paths |
|---|---:|---:|---:|---:|
| S10 | 0.99816 | 0.00184 | 0.00431 | 6 |

## Strongest baseline per size (lowest mean frame time of the three)

- S10: obj_frustum

## Share of objects removed

- S10: by the frustum 50.9 %; by the pyramid (of the frustum's kept) 0.0 %

## Wrongly dropped by the pyramid arm (reference: an untimed render, reported only)

- S10: 0 object-frames of 7354 visible (0.000 %)

## Rows missing

- none

## Notes

- Measurement only: no method is passed or failed.
- The pyramid arms use the previous frame's depth (not reprojected); wrongly dropped counts are the report of that.
- Quick runs time one size with few paths: wiring, the A/A control and the estimate only, never a result.
