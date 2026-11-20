# Idea 171 hole report (step 1b, 1c): S10, seed 1337, first 128 frames

Untimed. Holes = wrongly hidden parts or pixels, reported only, never a criterion. Pixel holes use the
exact per-object reference (167's). 'Alone' = the object drawn by itself, object-frame camera (167's
reference). 'With neighbours' = the object's front pixels with the whole scene's depth in front of it
(world camera). The 'parts' columns use the alone reference, as 167 does.

## Self-check against idea 167's stats pass (parts columns, same path, seed 1337)

| path | arm | parts hole % (this report) | parts hole % (167 stats pass) | difference (points) | result |
|---|---|---:|---:|---:|---|
| walk-through (mix_1) | v3 | 4.00 | 20.18 | 16.18 | DIFFERS |
| walk-through (mix_1) | onion4 | 1.42 | 17.88 | 16.46 | DIFFERS |
| slow (slow_5) | v3 | 1.58 | 17.73 | 16.16 | DIFFERS |
| slow (slow_5) | onion4 | 1.39 | 16.16 | 14.77 | DIFFERS |
| in-place (inplace_9) | v3 | 0.40 | 38.89 | 38.48 | DIFFERS |
| in-place (inplace_9) | onion4 | 0.34 | 42.15 | 41.80 | DIFFERS |

Self-check: NOT all within 0.5 points.

NOTE, fault found and fixed in this copy (audit 171, 2026-11-19): the cull read the part table from
whatever buffer was last bound at binding 0, so a cache arm's commands could describe another mesh's
parts. Idea 167's stats pass and the timing run used that wrong binding. This report uses the fixed
tool; the parts columns differ from 167's stats pass by design (see the audit file). The pixel columns
agree with a GPU coverage count of the arm's own draw (the last column of the CSVs).

## Headline per path and arm

| path | arm | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | pixels covered by neighbours (% of world-camera alone) |
|---|---|---:|---:|---:|---:|---:|
| walk-through (mix_1) | v3 | 721 (688) | 4.00 | 0.37 | 0.37 | 0.01 |
| walk-through (mix_1) | onion4 | 721 (688) | 1.42 | 0.08 | 0.08 | 0.01 |
| slow (slow_5) | v3 | 262 (256) | 1.58 | 0.04 | 0.04 | 0.00 |
| slow (slow_5) | onion4 | 262 (256) | 1.39 | 0.04 | 0.04 | 0.00 |
| in-place (inplace_9) | v3 | 282 (195) | 0.40 | 0.02 | 0.01 | 0.00 |
| in-place (inplace_9) | onion4 | 282 (195) | 0.34 | 0.01 | 0.01 | 0.00 |

## Arm v3, the three paths pooled

Pooled headline: hole % parts 2.61, pixels alone 0.14, pixels with neighbours 0.14.

### v3: by distance (object radii)

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| below 2 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 2-5 | 217 (128) | 1.86 | 0.03 | 0.03 | 44.45 | 10.70 |
| 5-10 | 753 (717) | 1.27 | 0.07 | 0.07 | 46.62 | 24.13 |
| 10-20 | 295 (294) | 7.39 | 1.02 | 1.02 | 8.92 | 65.17 |
| above 20 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

### v3: by elevation of the camera (degrees, object frame)

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| below 0 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 0-15 | 956 (919) | 2.71 | 0.26 | 0.26 | 45.84 | 84.11 |
| 15-30 | 309 (220) | 2.32 | 0.04 | 0.04 | 54.16 | 15.89 |
| 30-60 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| above 60 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

### v3: by off-axis angle (degrees)

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| 0-10 | 205 (205) | 1.30 | 0.12 | 0.12 | 12.68 | 10.82 |
| 10-20 | 556 (556) | 3.09 | 0.15 | 0.15 | 64.18 | 68.98 |
| 20-40 | 415 (378) | 2.83 | 0.12 | 0.12 | 23.14 | 20.19 |
| above 40 | 89 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

### v3: by mesh

| mesh | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| T100k_1.obj | 252 (251) | 5.69 | 0.13 | 0.13 | 15.91 | 14.58 |
| T250k_1.obj | 134 (118) | 2.58 | 0.34 | 0.34 | 3.48 | 8.52 |
| T250k_3.obj | 371 (363) | 3.63 | 0.34 | 0.34 | 25.68 | 62.46 |
| T500k_1.obj | 296 (196) | 1.78 | 0.04 | 0.04 | 45.91 | 11.86 |
| T500k_3.obj | 212 (211) | 0.47 | 0.04 | 0.04 | 9.03 | 2.58 |


## Arm onion4, the three paths pooled

Pooled headline: hole % parts 1.25, pixels alone 0.05, pixels with neighbours 0.05.

### onion4: by distance (object radii)

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| below 2 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 2-5 | 217 (128) | 1.66 | 0.03 | 0.03 | 44.45 | 28.89 |
| 5-10 | 753 (717) | 0.94 | 0.04 | 0.04 | 46.62 | 43.31 |
| 10-20 | 295 (294) | 1.75 | 0.14 | 0.14 | 8.92 | 27.80 |
| above 20 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

### onion4: by elevation of the camera (degrees, object frame)

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| below 0 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 0-15 | 956 (919) | 0.97 | 0.06 | 0.06 | 45.84 | 57.46 |
| 15-30 | 309 (220) | 2.06 | 0.04 | 0.04 | 54.16 | 42.54 |
| 30-60 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| above 60 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

### onion4: by off-axis angle (degrees)

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| 0-10 | 205 (205) | 0.75 | 0.05 | 0.05 | 12.68 | 14.82 |
| 10-20 | 556 (556) | 1.30 | 0.04 | 0.04 | 64.18 | 59.81 |
| 20-40 | 415 (378) | 1.80 | 0.05 | 0.05 | 23.14 | 25.37 |
| above 40 | 89 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

### onion4: by mesh

| mesh | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| T100k_1.obj | 252 (251) | 3.84 | 0.09 | 0.08 | 15.91 | 29.22 |
| T250k_1.obj | 134 (118) | 1.25 | 0.15 | 0.15 | 3.48 | 10.97 |
| T250k_3.obj | 371 (363) | 0.83 | 0.04 | 0.04 | 25.68 | 22.68 |
| T500k_1.obj | 296 (196) | 1.53 | 0.03 | 0.03 | 45.91 | 30.70 |
| T500k_3.obj | 212 (211) | 0.39 | 0.03 | 0.03 | 9.03 | 6.42 |


## Path walk-through (mix_1): by distance and by off-axis angle, both arms

Arm v3: total pixel holes with neighbours 0.37 %, parts 4.00 %.

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| below 2 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 2-5 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 5-10 | 426 (394) | 1.75 | 0.11 | 0.11 | 71.76 | 21.74 |
| 10-20 | 295 (294) | 7.39 | 1.02 | 1.02 | 28.24 | 78.26 |
| above 20 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| 0-10 | 77 (77) | 1.52 | 0.20 | 0.20 | 14.07 | 7.76 |
| 10-20 | 373 (373) | 4.85 | 0.43 | 0.43 | 61.88 | 71.98 |
| 20-40 | 271 (238) | 4.02 | 0.31 | 0.31 | 24.04 | 20.26 |
| above 40 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

Arm onion4: total pixel holes with neighbours 0.08 %, parts 1.42 %.

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| below 2 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 2-5 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 5-10 | 426 (394) | 1.20 | 0.06 | 0.06 | 71.76 | 50.50 |
| 10-20 | 295 (294) | 1.75 | 0.14 | 0.14 | 28.24 | 49.50 |
| above 20 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| 0-10 | 77 (77) | 0.43 | 0.04 | 0.04 | 14.07 | 6.47 |
| 10-20 | 373 (373) | 1.51 | 0.09 | 0.09 | 61.88 | 64.30 |
| 20-40 | 271 (238) | 2.22 | 0.10 | 0.10 | 24.04 | 29.23 |
| above 40 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |


## Path slow (slow_5): by distance and by off-axis angle, both arms

Arm v3: total pixel holes with neighbours 0.04 %, parts 1.58 %.

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| below 2 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 2-5 | 134 (128) | 1.86 | 0.03 | 0.03 | 84.37 | 71.04 |
| 5-10 | 128 (128) | 1.14 | 0.07 | 0.07 | 15.63 | 28.96 |
| 10-20 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| above 20 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| 0-10 | 128 (128) | 1.14 | 0.07 | 0.07 | 15.63 | 28.96 |
| 10-20 | 87 (87) | 1.78 | 0.03 | 0.03 | 59.18 | 50.28 |
| 20-40 | 41 (41) | 2.11 | 0.03 | 0.03 | 25.19 | 20.76 |
| above 40 | 6 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

Arm onion4: total pixel holes with neighbours 0.04 %, parts 1.39 %.

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| below 2 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 2-5 | 134 (128) | 1.66 | 0.03 | 0.03 | 84.37 | 72.09 |
| 5-10 | 128 (128) | 0.98 | 0.06 | 0.06 | 15.63 | 27.91 |
| 10-20 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| above 20 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| 0-10 | 128 (128) | 0.98 | 0.06 | 0.06 | 15.63 | 27.91 |
| 10-20 | 87 (87) | 1.59 | 0.03 | 0.03 | 59.18 | 51.14 |
| 20-40 | 41 (41) | 1.87 | 0.03 | 0.03 | 25.19 | 20.95 |
| above 40 | 6 (0) | n/a | n/a | n/a | 0.00 | 0.00 |


## Path in-place (inplace_9): by distance and by off-axis angle, both arms

Arm v3: total pixel holes with neighbours 0.01 %, parts 0.40 %.

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| below 2 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 2-5 | 83 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 5-10 | 199 (195) | 0.40 | 0.02 | 0.01 | 100.00 | 100.00 |
| 10-20 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| above 20 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| 0-10 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 10-20 | 96 (96) | 0.43 | 0.02 | 0.02 | 85.56 | 88.25 |
| 20-40 | 103 (99) | 0.28 | 0.02 | 0.01 | 14.44 | 11.75 |
| above 40 | 83 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

Arm onion4: total pixel holes with neighbours 0.01 %, parts 0.34 %.

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| below 2 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 2-5 | 83 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 5-10 | 199 (195) | 0.34 | 0.01 | 0.01 | 100.00 | 100.00 |
| 10-20 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| above 20 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | share of all visible px (with neighbours) | share of all hidden px (with neighbours) |
|---|---:|---:|---:|---:|---:|---:|
| 0-10 | 0 (0) | n/a | n/a | n/a | 0.00 | 0.00 |
| 10-20 | 96 (96) | 0.36 | 0.01 | 0.01 | 85.56 | 85.06 |
| 20-40 | 103 (99) | 0.27 | 0.01 | 0.01 | 14.44 | 14.94 |
| above 40 | 83 (0) | n/a | n/a | n/a | 0.00 | 0.00 |

