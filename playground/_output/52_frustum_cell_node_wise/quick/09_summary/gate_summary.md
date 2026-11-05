# 52_frustum_cell_node_wise - gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v24_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 7]  
configuration: C_T2_S2_uniform_sphere, chosen on training views; workload: W_ray  
held-out views: 6, depths 0..3  
gate: for every seed: pooled per-cell model net gain (restart and duplicate overhead charged) over the whole-view tree at equal node count on the held-out views >= 1 %  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/2 seeds pass**

| seed | net gain % (GATE) | gross gain % | oracle net gain % on these trees | arm vs whole-view SAH % | baseline vs whole-view SAH % | cell's tree nodes / whole | stored nodes / whole | refused splits |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1337 | -11.338 | -7.377 | -11.338 | -11.338 | 0.000 | 1.0000 | 1.1667 | 0 |
| 7 | -8.205 | -4.356 | -7.123 | -11.338 | -2.895 | 0.9954 | 0.9954 | 0 |

Only the gate column decides. A positive gain means a lower cost than the baseline. Equal node count here: no cell's tree forces more nodes than the whole-view tree, and the node column measures the built BVHs traversed. A view that uses several depths stores several trees, which the stored column measures; that storage is not charged to the gate.
