# Depth budget sweep report

Command: `C:\Users\Gica\Github_Clones\NOSP-\build\bin\nosp_depth_budget_sweep.exe --mesh bunny --shells 0.4,0.6,1,2,4,8 --directions 256 --mode both --report --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\07_asymmetric_split_depth\full\01_sweep\sweep\bunny`

Generated from the CSV tables below; every verdict sentence is computed, none is typed by hand.

## 1. Far-share pre-gate

| mesh | views | median f |
|---|---|---|
| bunny | 1536 | 0.2085 |

FAIL: occlusion does not leave the far side idle (median f <= 0.2 required on the bunny and on >= 1 contrast mesh; not met for: bunny. The equal-budget gate still runs on its own.

## 2. Mode A: labelled plane levels (dNear x dFar)

### bunny, shell 0 (scale 0.4)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9776 | 0.9743 | 0.9709 | 0.9680 |
| 1 | 0.9675 | 0.9642 | 0.9608 | 0.9579 |
| 2 | 0.9601 | 0.9567 | 0.9533 | 0.9505 |
| 3 | 0.9537 | 0.9503 | 0.9469 | 0.9441 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | - | - | 1.0239 |
| 1 | - | 1.0000 | - | 0.9987 |
| 2 | 0.9931 | - | 1.0000 | - |
| 3 | 1.0045 | 1.0024 | - | 1.0000 |

### bunny, shell 1 (scale 0.6)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9917 | 0.9872 | 0.9836 | 0.9804 |
| 1 | 0.9878 | 0.9833 | 0.9797 | 0.9765 |
| 2 | 0.9840 | 0.9796 | 0.9759 | 0.9727 |
| 3 | 0.9803 | 0.9759 | 0.9723 | 0.9690 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | - | - | - |
| 1 | - | 1.0000 | - | - |
| 2 | - | - | 1.0000 | - |
| 3 | 1.0060 | 1.0020 | - | 1.0000 |

### bunny, shell 2 (scale 1)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9932 | 0.9899 | 0.9870 | 0.9836 |
| 1 | 0.9896 | 0.9862 | 0.9834 | 0.9799 |
| 2 | 0.9865 | 0.9832 | 0.9803 | 0.9769 |
| 3 | 0.9829 | 0.9796 | 0.9767 | 0.9733 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | - | - | 1.0041 |
| 1 | - | 1.0000 | - | - |
| 2 | - | - | 1.0000 | - |
| 3 | 1.0041 | 0.9984 | - | 1.0000 |

### bunny, shell 3 (scale 2)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9900 | 0.9869 | 0.9841 | 0.9801 |
| 1 | 0.9858 | 0.9827 | 0.9799 | 0.9760 |
| 2 | 0.9817 | 0.9786 | 0.9758 | 0.9719 |
| 3 | 0.9768 | 0.9737 | 0.9709 | 0.9670 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | - | - | 1.0069 |
| 1 | - | 1.0000 | - | - |
| 2 | - | - | 1.0000 | - |
| 3 | 1.0013 | - | - | 1.0000 |

### bunny, shell 4 (scale 4)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9842 | 0.9816 | 0.9789 | 0.9760 |
| 1 | 0.9804 | 0.9778 | 0.9751 | 0.9722 |
| 2 | 0.9773 | 0.9746 | 0.9719 | 0.9691 |
| 3 | 0.9732 | 0.9706 | 0.9679 | 0.9650 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | - | - | 1.0048 |
| 1 | - | 1.0000 | - | - |
| 2 | - | - | 1.0000 | - |
| 3 | 1.0066 | - | - | 1.0000 |

### bunny, shell 5 (scale 8)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9892 | 0.9878 | 0.9863 | 0.9847 |
| 1 | 0.9871 | 0.9857 | 0.9842 | 0.9826 |
| 2 | 0.9849 | 0.9835 | 0.9820 | 0.9805 |
| 3 | 0.9828 | 0.9814 | 0.9799 | 0.9783 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | - | 1.0000 | 1.0029 |
| 1 | - | 1.0000 | - | 1.0021 |
| 2 | 1.0038 | - | 1.0000 | - |
| 3 | 1.0015 | 1.0002 | - | 1.0000 |

**Mode A decision gate:** NOT USEFUL: no asymmetric setting beats its equal-budget symmetric reference by >= 1 % on >= 2 shells for both the bunny and a contrast mesh (bunny 0/6 shells).

## 3. Mode B: SAH granularity per side, Pareto readout

| mesh | shell | kind | near | far | role | C/C_SAH | nodes | build ms | f | front(nodes) | front(ms) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| bunny | 0 | leaf | 4 | 4 | symmetric | 0.9776 | 3293.0 | 2.419 | 0.338 | yes |  |
| bunny | 0 | leaf | 4 | 8 | coarse_far | 0.9982 | 2355.1 | 2.165 | 0.349 | yes | yes |
| bunny | 0 | leaf | 4 | 16 | coarse_far | 1.0641 | 1836.2 | 1.938 | 0.380 |  | yes |
| bunny | 0 | leaf | 4 | 32 | coarse_far | 1.2194 | 1566.8 | 1.766 | 0.439 |  | yes |
| bunny | 0 | leaf | 8 | 8 | symmetric | 1.0412 | 1746.6 | 2.013 | 0.337 | yes | yes |
| bunny | 0 | leaf | 8 | 16 | coarse_far | 1.1071 | 1227.7 | 1.784 | 0.368 | yes | yes |
| bunny | 0 | leaf | 8 | 32 | coarse_far | 1.2625 | 958.3 | 1.603 | 0.426 |  | yes |
| bunny | 0 | leaf | 16 | 16 | symmetric | 1.2472 | 892.5 | 1.631 | 0.334 | yes | yes |
| bunny | 0 | leaf | 16 | 32 | coarse_far | 1.4026 | 623.1 | 1.451 | 0.392 | yes | yes |
| bunny | 0 | leaf | 32 | 32 | symmetric | 1.7175 | 450.6 | 1.346 | 0.334 | yes | yes |
| bunny | 0 | depth | 4 | 4 | symmetric | 13.4274 | 31.0 | 0.811 | 0.432 | yes | yes |
| bunny | 0 | depth | 8 | 4 | coarse_far | 6.8275 | 268.0 | 1.071 | 0.743 | yes | yes |
| bunny | 0 | depth | 8 | 8 | symmetric | 1.6142 | 507.5 | 1.387 | 0.387 | yes | yes |
| bunny | 0 | depth | 16 | 16 | symmetric | 0.9776 | 3293.0 | 2.422 | 0.338 | yes |  |
| bunny | 0 | depth | 16 | 48 | coarse_near | 0.9776 | 3293.0 | 2.415 | 0.338 | yes |  |
| bunny | 0 | depth | 48 | 16 | coarse_far | 0.9776 | 3293.0 | 2.429 | 0.338 | yes |  |
| bunny | 0 | depth | 48 | 48 | symmetric | 0.9776 | 3293.0 | 2.411 | 0.338 | yes | yes |
| bunny | 1 | leaf | 4 | 4 | symmetric | 0.9917 | 3289.4 | 2.447 | 0.444 | yes | yes |
| bunny | 1 | leaf | 4 | 8 | coarse_far | 1.0179 | 2332.0 | 2.194 | 0.458 | yes | yes |
| bunny | 1 | leaf | 4 | 16 | coarse_far | 1.1041 | 1797.7 | 1.958 | 0.496 |  | yes |
| bunny | 1 | leaf | 8 | 8 | symmetric | 1.0515 | 1747.1 | 2.041 | 0.444 | yes | yes |
| bunny | 1 | leaf | 8 | 16 | coarse_far | 1.1376 | 1212.9 | 1.801 | 0.482 | yes | yes |
| bunny | 1 | leaf | 8 | 32 | coarse_far | 1.3415 | 938.6 | 1.618 | 0.553 |  | yes |
| bunny | 1 | leaf | 16 | 16 | symmetric | 1.2460 | 892.4 | 1.663 | 0.444 | yes | yes |
| bunny | 1 | leaf | 16 | 32 | coarse_far | 1.4499 | 618.1 | 1.470 | 0.515 | yes | yes |
| bunny | 1 | leaf | 32 | 32 | symmetric | 1.7090 | 451.2 | 1.365 | 0.443 | yes | yes |
| bunny | 1 | depth | 4 | 4 | symmetric | 14.5731 | 31.0 | 0.822 | 0.568 | yes | yes |
| bunny | 1 | depth | 4 | 8 | coarse_near | 7.0928 | 271.0 | 1.176 | 0.180 | yes | yes |
| bunny | 1 | depth | 8 | 4 | coarse_far | 9.1698 | 269.5 | 1.079 | 0.873 | yes | yes |
| bunny | 1 | depth | 8 | 8 | symmetric | 1.6896 | 509.5 | 1.415 | 0.513 | yes | yes |
| bunny | 1 | depth | 16 | 16 | symmetric | 0.9917 | 3289.4 | 2.466 | 0.444 | yes |  |
| bunny | 1 | depth | 16 | 48 | coarse_near | 0.9917 | 3289.4 | 2.456 | 0.444 | yes |  |
| bunny | 1 | depth | 48 | 16 | coarse_far | 0.9917 | 3289.4 | 2.468 | 0.444 | yes |  |
| bunny | 1 | depth | 48 | 48 | symmetric | 0.9917 | 3289.4 | 2.456 | 0.444 | yes |  |
| bunny | 2 | leaf | 4 | 4 | symmetric | 0.9932 | 3292.4 | 2.472 | 0.431 | yes |  |
| bunny | 2 | leaf | 4 | 8 | coarse_far | 1.0184 | 2393.7 | 2.232 | 0.444 | yes | yes |
| bunny | 2 | leaf | 4 | 16 | coarse_far | 1.1016 | 1892.3 | 2.002 | 0.482 |  | yes |
| bunny | 2 | leaf | 8 | 8 | symmetric | 1.0477 | 1747.1 | 2.059 | 0.432 | yes | yes |
| bunny | 2 | leaf | 8 | 16 | coarse_far | 1.1309 | 1245.7 | 1.826 | 0.471 | yes | yes |
| bunny | 2 | leaf | 8 | 32 | coarse_far | 1.3285 | 988.6 | 1.650 | 0.543 |  | yes |
| bunny | 2 | leaf | 16 | 16 | symmetric | 1.2256 | 891.4 | 1.663 | 0.438 | yes | yes |
| bunny | 2 | leaf | 16 | 32 | coarse_far | 1.4233 | 634.2 | 1.490 | 0.509 | yes | yes |
| bunny | 2 | leaf | 32 | 32 | symmetric | 1.6493 | 450.4 | 1.361 | 0.445 | yes | yes |
| bunny | 2 | depth | 4 | 4 | symmetric | 14.1800 | 31.0 | 0.813 | 0.549 | yes | yes |
| bunny | 2 | depth | 4 | 8 | coarse_near | 7.2304 | 270.5 | 1.156 | 0.182 | yes | yes |
| bunny | 2 | depth | 8 | 4 | coarse_far | 8.6227 | 269.6 | 1.091 | 0.844 | yes | yes |
| bunny | 2 | depth | 16 | 16 | symmetric | 0.9932 | 3292.4 | 2.480 | 0.431 | yes |  |
| bunny | 2 | depth | 16 | 48 | coarse_near | 0.9932 | 3292.4 | 2.468 | 0.431 | yes |  |
| bunny | 2 | depth | 48 | 16 | coarse_far | 0.9932 | 3292.4 | 2.469 | 0.431 | yes |  |
| bunny | 2 | depth | 48 | 48 | symmetric | 0.9932 | 3292.4 | 2.456 | 0.431 | yes | yes |
| bunny | 3 | leaf | 4 | 4 | symmetric | 0.9900 | 3294.0 | 2.445 | 0.308 | yes |  |
| bunny | 3 | leaf | 4 | 8 | coarse_far | 1.0073 | 2469.4 | 2.224 | 0.320 | yes | yes |
| bunny | 3 | leaf | 4 | 16 | coarse_far | 1.0654 | 2014.2 | 2.017 | 0.355 |  | yes |
| bunny | 3 | leaf | 8 | 8 | symmetric | 1.0295 | 1744.7 | 2.023 | 0.313 | yes | yes |
| bunny | 3 | leaf | 8 | 16 | coarse_far | 1.0875 | 1289.6 | 1.824 | 0.348 | yes | yes |
| bunny | 3 | leaf | 16 | 16 | symmetric | 1.1587 | 891.5 | 1.644 | 0.328 | yes | yes |
| bunny | 3 | leaf | 16 | 32 | coarse_far | 1.2990 | 656.8 | 1.489 | 0.397 | yes | yes |
| bunny | 3 | leaf | 32 | 32 | symmetric | 1.4697 | 450.3 | 1.344 | 0.355 | yes | yes |
| bunny | 3 | depth | 4 | 4 | symmetric | 10.9469 | 31.0 | 0.801 | 0.475 | yes | yes |
| bunny | 3 | depth | 8 | 4 | coarse_far | 6.1088 | 270.4 | 1.087 | 0.783 | yes | yes |
| bunny | 3 | depth | 16 | 16 | symmetric | 0.9900 | 3294.0 | 2.447 | 0.308 | yes |  |
| bunny | 3 | depth | 16 | 48 | coarse_near | 0.9900 | 3294.0 | 2.444 | 0.308 | yes | yes |
| bunny | 3 | depth | 48 | 16 | coarse_far | 0.9900 | 3294.0 | 2.449 | 0.308 | yes |  |
| bunny | 3 | depth | 48 | 48 | symmetric | 0.9900 | 3294.0 | 2.444 | 0.308 | yes |  |
| bunny | 4 | leaf | 4 | 4 | symmetric | 0.9842 | 3294.9 | 2.448 | 0.144 | yes |  |
| bunny | 4 | leaf | 4 | 8 | coarse_far | 0.9923 | 2516.4 | 2.239 | 0.151 | yes | yes |
| bunny | 4 | leaf | 8 | 8 | symmetric | 1.0029 | 1745.2 | 2.028 | 0.149 | yes | yes |
| bunny | 4 | leaf | 8 | 16 | coarse_far | 1.0295 | 1315.3 | 1.835 | 0.171 | yes | yes |
| bunny | 4 | leaf | 16 | 8 | coarse_near | 1.0392 | 1321.8 | 1.835 | 0.145 |  | yes |
| bunny | 4 | leaf | 16 | 16 | symmetric | 1.0658 | 891.8 | 1.646 | 0.165 | yes | yes |
| bunny | 4 | leaf | 16 | 32 | coarse_far | 1.1281 | 669.9 | 1.492 | 0.210 | yes | yes |
| bunny | 4 | leaf | 32 | 32 | symmetric | 1.2107 | 450.5 | 1.344 | 0.197 | yes | yes |
| bunny | 4 | depth | 4 | 4 | symmetric | 5.7555 | 31.0 | 0.799 | 0.401 | yes | yes |
| bunny | 4 | depth | 4 | 8 | coarse_near | 3.7116 | 270.6 | 1.087 | 0.091 |  | yes |
| bunny | 4 | depth | 8 | 4 | coarse_far | 3.2652 | 270.6 | 1.087 | 0.636 | yes | yes |
| bunny | 4 | depth | 16 | 16 | symmetric | 0.9842 | 3294.9 | 2.444 | 0.144 | yes |  |
| bunny | 4 | depth | 16 | 48 | coarse_near | 0.9842 | 3294.9 | 2.438 | 0.144 | yes |  |
| bunny | 4 | depth | 48 | 16 | coarse_far | 0.9842 | 3294.9 | 2.443 | 0.144 | yes |  |
| bunny | 4 | depth | 48 | 48 | symmetric | 0.9842 | 3294.9 | 2.436 | 0.144 | yes | yes |
| bunny | 5 | leaf | 4 | 4 | symmetric | 0.9892 | 3293.1 | 2.425 | 0.043 | yes |  |
| bunny | 5 | leaf | 4 | 8 | coarse_far | 0.9915 | 2582.8 | 2.241 | 0.045 | yes | yes |
| bunny | 5 | leaf | 8 | 4 | coarse_near | 0.9927 | 2456.2 | 2.209 | 0.043 | yes | yes |
| bunny | 5 | leaf | 8 | 8 | symmetric | 0.9950 | 1745.9 | 2.018 | 0.045 | yes | yes |
| bunny | 5 | leaf | 8 | 16 | coarse_far | 1.0025 | 1352.7 | 1.841 | 0.052 | yes | yes |
| bunny | 5 | leaf | 16 | 8 | coarse_near | 1.0066 | 1284.3 | 1.807 | 0.045 | yes | yes |
| bunny | 5 | leaf | 16 | 16 | symmetric | 1.0141 | 891.1 | 1.629 | 0.052 | yes | yes |
| bunny | 5 | leaf | 16 | 32 | coarse_far | 1.0331 | 689.4 | 1.488 | 0.069 | yes | yes |
| bunny | 5 | leaf | 32 | 16 | coarse_near | 1.0422 | 652.8 | 1.468 | 0.050 | yes | yes |
| bunny | 5 | leaf | 32 | 32 | symmetric | 1.0612 | 451.1 | 1.337 | 0.067 | yes | yes |
| bunny | 5 | depth | 4 | 4 | symmetric | 2.5733 | 31.0 | 0.792 | 0.261 | yes | yes |
| bunny | 5 | depth | 4 | 8 | coarse_near | 1.9908 | 267.2 | 1.057 | 0.046 | yes | yes |
| bunny | 5 | depth | 8 | 4 | coarse_far | 1.6525 | 270.3 | 1.085 | 0.348 | yes | yes |
| bunny | 5 | depth | 16 | 16 | symmetric | 0.9892 | 3293.1 | 2.415 | 0.043 | yes |  |
| bunny | 5 | depth | 16 | 48 | coarse_near | 0.9892 | 3293.1 | 2.412 | 0.043 | yes | yes |
| bunny | 5 | depth | 48 | 16 | coarse_far | 0.9892 | 3293.1 | 2.419 | 0.043 | yes |  |
| bunny | 5 | depth | 48 | 48 | symmetric | 0.9892 | 3293.1 | 2.417 | 0.043 | yes |  |

Only Pareto-front rows are listed (full table: pareto.csv).

**Pareto gate:** FAIL: no coarse-far setting stays within 1 % of the symmetric default C/C_SAH with >= 20 % fewer nodes or less build time on >= 2 shells for both the bunny and a contrast mesh (bunny 2/6 shells).

## 4. Not covered

- Other root families: unavailable (the sweep builds only the labeller's axis-aligned view-optimal root); never substituted.
- occlusion-camera-motion-cost (camera-path near/far flip cost): not built.
