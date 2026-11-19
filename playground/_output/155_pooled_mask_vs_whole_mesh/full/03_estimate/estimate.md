# estimate

- pool stage: 18900 network rows (9 meshes x 3 seeds x 100 regions x 7 points), one row per camera point, on the GPU, one batch per mesh and seed
- no other stage runs a network (fixed, holes, timing, score: none)
- timing stage: 1.94e+08 timed iterations (1920 frames x 25 rounds x 7 arms x 64 draws per mesh), 4.66e+13 triangle-iterations
- pool stage: about 76 s (quick: 2.8 s for 700 rows)
- timing stage: about 2.03 h (quick: 32 s scaled by the iterations, plus 0.16 ns per extra triangle drawn; every arm counted as the whole mesh)
- FULL RUN estimate (scaled from the completed quick run): pool about 1.3 min, timing about 121.7 min, total about 123 min (2.05 h)
