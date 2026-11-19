# Depth budget sweep report

Command: `C:\Users\Gica\Github_Clones\NOSP-\build\bin\nosp_depth_budget_sweep.exe --mesh elongated_diagonal --shells 1,2 --directions 16 --mode A --report --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\07_asymmetric_split_depth\quick\01_sweep\sweep\elongated_diagonal`

Generated from the CSV tables below; every verdict sentence is computed, none is typed by hand.

## 1. Far-share pre-gate

| mesh | views | median f |
|---|---|---|
| elongated_diagonal | 32 | 0.2100 |

FAIL: occlusion does not leave the far side idle (median f <= 0.2 required on the bunny and on >= 1 contrast mesh; not met for: elongated_diagonal. The equal-budget gate still runs on its own.

## 2. Mode A: labelled plane levels (dNear x dFar)

### elongated_diagonal, shell 0 (scale 1)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9881 | 0.9882 | 0.9886 | 0.9886 |
| 1 | 0.9864 | 0.9865 | 0.9869 | 0.9869 |
| 2 | 0.9844 | 0.9845 | 0.9849 | 0.9850 |
| 3 | 0.9841 | 0.9842 | 0.9846 | 0.9846 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0010 | 1.0002 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0025 |
| 2 | 0.9987 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 0.9987 | 1.0000 | 1.0000 | 1.0000 |

### elongated_diagonal, shell 1 (scale 2)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9894 | 0.9892 | 0.9890 | 0.9890 |
| 1 | 0.9873 | 0.9871 | 0.9869 | 0.9869 |
| 2 | 0.9847 | 0.9845 | 0.9844 | 0.9844 |
| 3 | 0.9846 | 0.9844 | 0.9842 | 0.9842 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0012 | 1.0012 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 2 | 0.9985 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 0.9985 | 1.0000 | 1.0000 | 1.0000 |

**Mode A decision gate:** NOT USEFUL: no asymmetric setting beats its equal-budget symmetric reference by >= 1 % on >= 2 shells for both the bunny and a contrast mesh (elongated_diagonal 0/2 shells).

## 3. Mode B: SAH granularity per side, Pareto readout

No mode B rows supplied.

## 4. Not covered

- Other root families: unavailable (the sweep builds only the labeller's axis-aligned view-optimal root); never substituted.
- occlusion-camera-motion-cost (camera-path near/far flip cost): not built.
