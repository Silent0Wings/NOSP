# Depth budget sweep report

Command: `C:\Users\Gica\Github_Clones\NOSP-\build\bin\nosp_depth_budget_sweep.exe --mesh bunny --shells 1,2 --directions 16 --mode A --report --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\07_asymmetric_split_depth\quick\01_sweep\sweep\bunny`

Generated from the CSV tables below; every verdict sentence is computed, none is typed by hand.

## 1. Far-share pre-gate

| mesh | views | median f |
|---|---|---|
| bunny | 32 | 0.2983 |

FAIL: occlusion does not leave the far side idle (median f <= 0.2 required on the bunny and on >= 1 contrast mesh; not met for: bunny. The equal-budget gate still runs on its own.

## 2. Mode A: labelled plane levels (dNear x dFar)

### bunny, shell 0 (scale 1)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9927 | 0.9895 | 0.9867 | 0.9848 |
| 1 | 0.9885 | 0.9853 | 0.9825 | 0.9806 |
| 2 | 0.9842 | 0.9811 | 0.9783 | 0.9764 |
| 3 | 0.9796 | 0.9765 | 0.9737 | 0.9718 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | - | - | - |
| 1 | - | 1.0000 | - | - |
| 2 | - | - | 1.0000 | - |
| 3 | 0.9989 | - | - | 1.0000 |

### bunny, shell 1 (scale 2)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9869 | 0.9861 | 0.9824 | 0.9793 |
| 1 | 0.9802 | 0.9794 | 0.9757 | 0.9727 |
| 2 | 0.9774 | 0.9766 | 0.9729 | 0.9699 |
| 3 | 0.9707 | 0.9699 | 0.9662 | 0.9631 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | - | - | - |
| 1 | - | 1.0000 | - | - |
| 2 | - | - | 1.0000 | - |
| 3 | - | - | - | 1.0000 |

**Mode A decision gate:** NOT USEFUL: no asymmetric setting beats its equal-budget symmetric reference by >= 1 % on >= 2 shells for both the bunny and a contrast mesh (bunny 0/2 shells).

## 3. Mode B: SAH granularity per side, Pareto readout

No mode B rows supplied.

## 4. Not covered

- Other root families: unavailable (the sweep builds only the labeller's axis-aligned view-optimal root); never substituted.
- occlusion-camera-motion-cost (camera-path near/far flip cost): not built.
