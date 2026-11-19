# estimate

- pool stage: 700 network rows (1 meshes x 1 seeds x 100 regions x 7 points), one row per camera point, on the GPU, one batch per mesh and seed
- no other stage runs a network (fixed, holes, timing, score: none)
- timing stage: 2.46e+06 timed iterations (960 frames x 8 rounds x 5 arms x 64 draws per mesh), 2.12e+11 triangle-iterations
- PLANNED before the run (planning rates, not measured yet): pool about 8 s, timing about 53 s (0.9 min) at 86431 triangles per iteration
- quick run target: under 5 min
- FULL RUN, planned from the planning rates (not measured yet): pool about 0.1 min, timing about 139.6 min, total about 140 min (2.33 h)
