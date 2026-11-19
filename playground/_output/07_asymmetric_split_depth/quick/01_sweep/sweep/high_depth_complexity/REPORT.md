# Depth budget sweep report

Command: `C:\Users\Gica\Github_Clones\NOSP-\build\bin\nosp_depth_budget_sweep.exe --mesh high_depth_complexity --shells 1,2 --directions 16 --mode A --report --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\07_asymmetric_split_depth\quick\01_sweep\sweep\high_depth_complexity`

Generated from the CSV tables below; every verdict sentence is computed, none is typed by hand.

## 1. Far-share pre-gate

| mesh | views | median f |
|---|---|---|
| high_depth_complexity | 32 | 0.2617 |

FAIL: occlusion does not leave the far side idle (median f <= 0.2 required on the bunny and on >= 1 contrast mesh; not met for: high_depth_complexity. The equal-budget gate still runs on its own.

## 2. Mode A: labelled plane levels (dNear x dFar)

### high_depth_complexity, shell 0 (scale 1)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9582 | 0.9696 | 0.9813 | 0.9881 |
| 1 | 0.9582 | 0.9696 | 0.9813 | 0.9881 |
| 2 | 0.9582 | 0.9696 | 0.9813 | 0.9881 |
| 3 | 0.9582 | 0.9696 | 0.9813 | 0.9881 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0059 | 1.0016 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 2 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |

### high_depth_complexity, shell 1 (scale 2)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9753 | 0.9863 | 0.9964 | 1.0030 |
| 1 | 0.9747 | 0.9858 | 0.9958 | 1.0024 |
| 2 | 0.9753 | 0.9864 | 0.9965 | 1.0030 |
| 3 | 0.9755 | 0.9866 | 0.9967 | 1.0032 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0059 | 1.0013 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 2 | 0.9986 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 0.9995 | 1.0001 | 1.0000 | 1.0000 |

**Mode A decision gate:** NOT USEFUL: no asymmetric setting beats its equal-budget symmetric reference by >= 1 % on >= 2 shells for both the bunny and a contrast mesh (high_depth_complexity 0/2 shells).

## 3. Mode B: SAH granularity per side, Pareto readout

No mode B rows supplied.

## 4. Not covered

- Other root families: unavailable (the sweep builds only the labeller's axis-aligned view-optimal root); never substituted.
- occlusion-camera-motion-cost (camera-path near/far flip cost): not built.
