# Greedy versus joint depth-2 search

Written by `nosp_greedy_joint_check`. Costs are the frozen metric on full traced trees.

- Mesh: C:\Users\Gica\Github_Clones\NOSP-\external/3d/bunny.obj.txt (4968 triangles)
- Views: 32 (OrbitRig defaults), 32 valid; rays 64 x 64
- Grid: 153 candidates per plane (steps 50)
- Trees built: 1188800; elapsed 368.1 s on 14 threads

| Measure | Mean | Median | P90 | Max |
|---|---|---|---|---|
| Greedy gap, % of greedy cost | 0.7644 | 0.6302 | 1.6207 | 2.0877 |
| Greedy / SAH | 0.9874 | 0.9877 | 0.9981 | 1.0029 |
| Joint / SAH | 0.9798 | 0.9802 | 0.9883 | 0.9971 |

- Views where greedy already equals the joint optimum: 5 of 32
- Views where the joint root equals the greedy root: 8 of 32
- Largest decomposition error on a winner: 0.000000000
