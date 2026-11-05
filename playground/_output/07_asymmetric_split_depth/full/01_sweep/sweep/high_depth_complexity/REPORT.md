# Depth budget sweep report

Command: `C:\Users\Gica\Github_Clones\NOSP-\build\bin\nosp_depth_budget_sweep.exe --mesh high_depth_complexity --shells 0.4,0.6,1,2,4,8 --directions 256 --mode both --report --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\07_asymmetric_split_depth\full\01_sweep\sweep\high_depth_complexity`

Generated from the CSV tables below; every verdict sentence is computed, none is typed by hand.

## 1. Far-share pre-gate

| mesh | views | median f |
|---|---|---|
| high_depth_complexity | 1536 | 0.1528 |

FAIL: occlusion does not leave the far side idle (median f <= 0.2 required on the bunny and on >= 1 contrast mesh; not met. The equal-budget gate still runs on its own.

## 2. Mode A: labelled plane levels (dNear x dFar)

### high_depth_complexity, shell 0 (scale 0.4)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9382 | 0.9293 | 0.9204 | 0.9169 |
| 1 | 0.9330 | 0.9241 | 0.9152 | 0.9117 |
| 2 | 0.9322 | 0.9233 | 0.9143 | 0.9108 |
| 3 | 0.9322 | 0.9233 | 0.9143 | 0.9108 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 0.9990 | 1.0009 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0001 |
| 2 | 0.9998 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 0.9998 | 1.0000 | 1.0000 | 1.0000 |

### high_depth_complexity, shell 1 (scale 0.6)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9469 | 0.9553 | 0.9610 | 0.9626 |
| 1 | 0.9459 | 0.9543 | 0.9600 | 0.9616 |
| 2 | 0.9459 | 0.9543 | 0.9600 | 0.9616 |
| 3 | 0.9459 | 0.9543 | 0.9600 | 0.9616 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0039 | 0.9990 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 2 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |

### high_depth_complexity, shell 2 (scale 1)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9550 | 0.9674 | 0.9782 | 0.9853 |
| 1 | 0.9551 | 0.9675 | 0.9783 | 0.9854 |
| 2 | 0.9551 | 0.9675 | 0.9783 | 0.9854 |
| 3 | 0.9551 | 0.9675 | 0.9783 | 0.9854 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0050 | 1.0015 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 2 | 0.9996 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 0.9996 | 1.0000 | 1.0000 | 1.0000 |

### high_depth_complexity, shell 3 (scale 2)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9738 | 0.9849 | 0.9953 | 1.0022 |
| 1 | 0.9736 | 0.9847 | 0.9951 | 1.0020 |
| 2 | 0.9740 | 0.9851 | 0.9954 | 1.0023 |
| 3 | 0.9741 | 0.9852 | 0.9956 | 1.0025 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0050 | 1.0010 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 2 | 0.9985 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 0.9990 | 1.0001 | 1.0000 | 1.0000 |

### high_depth_complexity, shell 4 (scale 4)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9897 | 0.9956 | 1.0006 | 1.0043 |
| 1 | 0.9894 | 0.9953 | 1.0003 | 1.0041 |
| 2 | 0.9897 | 0.9956 | 1.0006 | 1.0043 |
| 3 | 0.9898 | 0.9957 | 1.0006 | 1.0044 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0020 | 1.0004 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0001 |
| 2 | 0.9993 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 0.9996 | 1.0000 | 1.0000 | 1.0000 |

### high_depth_complexity, shell 5 (scale 8)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9962 | 0.9979 | 0.9994 | 1.0006 |
| 1 | 0.9960 | 0.9978 | 0.9993 | 1.0004 |
| 2 | 0.9960 | 0.9978 | 0.9993 | 1.0005 |
| 3 | 0.9961 | 0.9978 | 0.9994 | 1.0005 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0005 | 1.0002 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 2 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 1.0000 | 1.0001 | 1.0000 | 1.0000 |

**Mode A decision gate:** NOT USEFUL: no asymmetric setting beats its equal-budget symmetric reference by >= 1 % on >= 2 shells for both the bunny and a contrast mesh (high_depth_complexity 0/6 shells).

## 3. Mode B: SAH granularity per side, Pareto readout

| mesh | shell | kind | near | far | role | C/C_SAH | nodes | build ms | f | front(nodes) | front(ms) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| high_depth_complexity | 0 | leaf | 1 | 8 | coarse_far | 0.9485 | 116.5 | 0.045 | 0.353 | yes |  |
| high_depth_complexity | 0 | leaf | 1 | 16 | coarse_far | 0.9607 | 73.9 | 0.038 | 0.359 | yes |  |
| high_depth_complexity | 0 | leaf | 2 | 8 | coarse_far | 0.9485 | 116.5 | 0.042 | 0.353 | yes |  |
| high_depth_complexity | 0 | leaf | 2 | 16 | coarse_far | 0.9607 | 73.9 | 0.035 | 0.359 | yes |  |
| high_depth_complexity | 0 | leaf | 4 | 8 | coarse_far | 0.9485 | 116.5 | 0.041 | 0.353 | yes | yes |
| high_depth_complexity | 0 | leaf | 4 | 16 | coarse_far | 0.9607 | 73.9 | 0.034 | 0.359 | yes | yes |
| high_depth_complexity | 0 | leaf | 8 | 16 | coarse_far | 0.9818 | 52.5 | 0.030 | 0.353 | yes | yes |
| high_depth_complexity | 0 | leaf | 16 | 16 | symmetric | 1.0062 | 31.0 | 0.027 | 0.346 | yes | yes |
| high_depth_complexity | 0 | leaf | 16 | 32 | coarse_far | 1.1689 | 22.0 | 0.023 | 0.419 | yes | yes |
| high_depth_complexity | 0 | leaf | 32 | 32 | symmetric | 1.4389 | 17.4 | 0.023 | 0.343 | yes | yes |
| high_depth_complexity | 0 | depth | 4 | 4 | symmetric | 1.0408 | 29.4 | 0.026 | 0.373 | yes | yes |
| high_depth_complexity | 0 | depth | 8 | 8 | symmetric | 0.9395 | 147.5 | 0.047 | 0.348 | yes |  |
| high_depth_complexity | 0 | depth | 8 | 16 | coarse_near | 0.9382 | 158.5 | 0.048 | 0.347 | yes |  |
| high_depth_complexity | 0 | depth | 8 | 48 | coarse_near | 0.9382 | 158.5 | 0.048 | 0.347 | yes |  |
| high_depth_complexity | 0 | depth | 16 | 48 | coarse_near | 0.9382 | 159.0 | 0.047 | 0.347 |  | yes |
| high_depth_complexity | 0 | depth | 48 | 8 | coarse_far | 0.9395 | 148.0 | 0.046 | 0.348 |  | yes |
| high_depth_complexity | 1 | leaf | 1 | 1 | symmetric | 0.9469 | 159.0 | 0.067 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 1 | 2 | coarse_far | 0.9469 | 159.0 | 0.056 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 1 | 4 | coarse_far | 0.9469 | 159.0 | 0.052 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 1 | 8 | coarse_far | 0.9598 | 114.5 | 0.045 | 0.447 | yes |  |
| high_depth_complexity | 1 | leaf | 1 | 16 | coarse_far | 0.9753 | 69.9 | 0.037 | 0.455 | yes |  |
| high_depth_complexity | 1 | leaf | 2 | 1 | coarse_near | 0.9469 | 159.0 | 0.057 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 2 | 2 | symmetric | 0.9469 | 159.0 | 0.051 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 2 | 4 | coarse_far | 0.9469 | 159.0 | 0.049 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 2 | 8 | coarse_far | 0.9598 | 114.5 | 0.042 | 0.447 | yes |  |
| high_depth_complexity | 1 | leaf | 2 | 16 | coarse_far | 0.9753 | 69.9 | 0.035 | 0.455 | yes |  |
| high_depth_complexity | 1 | leaf | 4 | 1 | coarse_near | 0.9469 | 159.0 | 0.057 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 4 | 2 | coarse_near | 0.9469 | 159.0 | 0.050 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 4 | 4 | symmetric | 0.9469 | 159.0 | 0.048 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 4 | 8 | coarse_far | 0.9598 | 114.5 | 0.040 | 0.447 | yes | yes |
| high_depth_complexity | 1 | leaf | 4 | 16 | coarse_far | 0.9753 | 69.9 | 0.033 | 0.455 | yes | yes |
| high_depth_complexity | 1 | leaf | 8 | 16 | coarse_far | 0.9929 | 50.5 | 0.031 | 0.448 | yes | yes |
| high_depth_complexity | 1 | leaf | 16 | 16 | symmetric | 1.0129 | 31.0 | 0.027 | 0.439 | yes | yes |
| high_depth_complexity | 1 | leaf | 16 | 32 | coarse_far | 1.2376 | 21.2 | 0.024 | 0.530 | yes | yes |
| high_depth_complexity | 1 | leaf | 32 | 16 | coarse_near | 1.2231 | 26.9 | 0.026 | 0.368 | yes | yes |
| high_depth_complexity | 1 | leaf | 32 | 32 | symmetric | 1.4478 | 17.1 | 0.023 | 0.457 | yes | yes |
| high_depth_complexity | 1 | depth | 4 | 4 | symmetric | 1.0861 | 28.6 | 0.027 | 0.481 | yes | yes |
| high_depth_complexity | 1 | depth | 4 | 8 | coarse_near | 0.9734 | 111.4 | 0.043 | 0.431 | yes |  |
| high_depth_complexity | 1 | depth | 8 | 8 | symmetric | 0.9491 | 146.5 | 0.048 | 0.441 | yes |  |
| high_depth_complexity | 1 | depth | 8 | 16 | coarse_near | 0.9469 | 159.0 | 0.049 | 0.440 | yes |  |
| high_depth_complexity | 1 | depth | 8 | 48 | coarse_near | 0.9469 | 159.0 | 0.048 | 0.440 | yes | yes |
| high_depth_complexity | 1 | depth | 16 | 8 | coarse_far | 0.9491 | 146.5 | 0.047 | 0.441 | yes |  |
| high_depth_complexity | 1 | depth | 16 | 16 | symmetric | 0.9469 | 159.0 | 0.048 | 0.440 | yes |  |
| high_depth_complexity | 1 | depth | 16 | 48 | coarse_near | 0.9469 | 159.0 | 0.048 | 0.440 | yes |  |
| high_depth_complexity | 1 | depth | 48 | 8 | coarse_far | 0.9491 | 146.5 | 0.047 | 0.441 | yes | yes |
| high_depth_complexity | 1 | depth | 48 | 16 | coarse_far | 0.9469 | 159.0 | 0.048 | 0.440 | yes |  |
| high_depth_complexity | 1 | depth | 48 | 48 | symmetric | 0.9469 | 159.0 | 0.048 | 0.440 | yes |  |
| high_depth_complexity | 2 | leaf | 1 | 1 | symmetric | 0.9550 | 159.0 | 0.068 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 1 | 2 | coarse_far | 0.9550 | 159.0 | 0.056 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 1 | 4 | coarse_far | 0.9550 | 159.0 | 0.052 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 1 | 8 | coarse_far | 0.9678 | 114.2 | 0.045 | 0.445 | yes |  |
| high_depth_complexity | 2 | leaf | 1 | 16 | coarse_far | 0.9831 | 69.3 | 0.037 | 0.453 | yes |  |
| high_depth_complexity | 2 | leaf | 2 | 1 | coarse_near | 0.9550 | 159.0 | 0.057 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 2 | 2 | symmetric | 0.9550 | 159.0 | 0.051 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 2 | 4 | coarse_far | 0.9550 | 159.0 | 0.049 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 2 | 8 | coarse_far | 0.9678 | 114.2 | 0.042 | 0.445 | yes |  |
| high_depth_complexity | 2 | leaf | 2 | 16 | coarse_far | 0.9831 | 69.3 | 0.034 | 0.453 | yes |  |
| high_depth_complexity | 2 | leaf | 4 | 1 | coarse_near | 0.9550 | 159.0 | 0.057 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 4 | 2 | coarse_near | 0.9550 | 159.0 | 0.051 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 4 | 4 | symmetric | 0.9550 | 159.0 | 0.049 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 4 | 8 | coarse_far | 0.9678 | 114.2 | 0.041 | 0.445 | yes | yes |
| high_depth_complexity | 2 | leaf | 4 | 16 | coarse_far | 0.9831 | 69.3 | 0.033 | 0.453 | yes | yes |
| high_depth_complexity | 2 | leaf | 8 | 8 | symmetric | 0.9831 | 95.0 | 0.038 | 0.439 | yes | yes |
| high_depth_complexity | 2 | leaf | 8 | 16 | coarse_far | 0.9984 | 50.2 | 0.031 | 0.447 | yes | yes |
| high_depth_complexity | 2 | leaf | 16 | 16 | symmetric | 1.0155 | 31.0 | 0.027 | 0.440 | yes | yes |
| high_depth_complexity | 2 | leaf | 16 | 32 | coarse_far | 1.2463 | 20.6 | 0.024 | 0.536 | yes | yes |
| high_depth_complexity | 2 | leaf | 32 | 16 | coarse_near | 1.1837 | 26.7 | 0.026 | 0.385 | yes | yes |
| high_depth_complexity | 2 | leaf | 32 | 32 | symmetric | 1.4145 | 16.4 | 0.023 | 0.478 | yes | yes |
| high_depth_complexity | 2 | depth | 4 | 4 | symmetric | 1.1057 | 27.9 | 0.026 | 0.486 | yes | yes |
| high_depth_complexity | 2 | depth | 4 | 8 | coarse_near | 0.9778 | 111.1 | 0.042 | 0.431 | yes |  |
| high_depth_complexity | 2 | depth | 8 | 8 | symmetric | 0.9576 | 146.2 | 0.047 | 0.440 | yes |  |
| high_depth_complexity | 2 | depth | 8 | 16 | coarse_near | 0.9550 | 159.0 | 0.049 | 0.438 | yes |  |
| high_depth_complexity | 2 | depth | 8 | 48 | coarse_near | 0.9550 | 159.0 | 0.049 | 0.438 | yes |  |
| high_depth_complexity | 2 | depth | 16 | 8 | coarse_far | 0.9576 | 146.2 | 0.047 | 0.440 | yes |  |
| high_depth_complexity | 2 | depth | 16 | 16 | symmetric | 0.9550 | 159.0 | 0.049 | 0.438 | yes |  |
| high_depth_complexity | 2 | depth | 16 | 48 | coarse_near | 0.9550 | 159.0 | 0.049 | 0.438 | yes |  |
| high_depth_complexity | 2 | depth | 48 | 8 | coarse_far | 0.9576 | 146.2 | 0.047 | 0.440 | yes | yes |
| high_depth_complexity | 2 | depth | 48 | 16 | coarse_far | 0.9550 | 159.0 | 0.048 | 0.438 | yes |  |
| high_depth_complexity | 2 | depth | 48 | 48 | symmetric | 0.9550 | 159.0 | 0.048 | 0.438 | yes | yes |
| high_depth_complexity | 3 | leaf | 1 | 1 | symmetric | 0.9738 | 159.0 | 0.064 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 1 | 2 | coarse_far | 0.9738 | 159.0 | 0.054 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 1 | 4 | coarse_far | 0.9738 | 159.0 | 0.051 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 1 | 8 | coarse_far | 0.9833 | 114.1 | 0.044 | 0.325 | yes |  |
| high_depth_complexity | 3 | leaf | 1 | 16 | coarse_far | 0.9949 | 69.2 | 0.036 | 0.333 | yes |  |
| high_depth_complexity | 3 | leaf | 2 | 1 | coarse_near | 0.9738 | 159.0 | 0.056 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 2 | 2 | symmetric | 0.9738 | 159.0 | 0.050 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 2 | 4 | coarse_far | 0.9738 | 159.0 | 0.048 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 2 | 8 | coarse_far | 0.9833 | 114.1 | 0.041 | 0.325 | yes |  |
| high_depth_complexity | 3 | leaf | 2 | 16 | coarse_far | 0.9949 | 69.2 | 0.033 | 0.333 | yes |  |
| high_depth_complexity | 3 | leaf | 4 | 1 | coarse_near | 0.9738 | 159.0 | 0.054 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 4 | 2 | coarse_near | 0.9738 | 159.0 | 0.049 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 4 | 4 | symmetric | 0.9738 | 159.0 | 0.047 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 4 | 8 | coarse_far | 0.9833 | 114.1 | 0.040 | 0.325 | yes | yes |
| high_depth_complexity | 3 | leaf | 4 | 16 | coarse_far | 0.9949 | 69.2 | 0.032 | 0.333 | yes | yes |
| high_depth_complexity | 3 | leaf | 8 | 8 | symmetric | 0.9935 | 95.0 | 0.036 | 0.322 | yes | yes |
| high_depth_complexity | 3 | leaf | 8 | 16 | coarse_far | 1.0051 | 50.1 | 0.030 | 0.330 | yes | yes |
| high_depth_complexity | 3 | leaf | 16 | 16 | symmetric | 1.0166 | 31.0 | 0.026 | 0.326 | yes | yes |
| high_depth_complexity | 3 | leaf | 16 | 32 | coarse_far | 1.1868 | 20.6 | 0.023 | 0.419 | yes | yes |
| high_depth_complexity | 3 | leaf | 32 | 16 | coarse_near | 1.1214 | 26.9 | 0.025 | 0.300 | yes | yes |
| high_depth_complexity | 3 | leaf | 32 | 32 | symmetric | 1.2917 | 16.5 | 0.022 | 0.389 | yes | yes |
| high_depth_complexity | 3 | depth | 4 | 4 | symmetric | 1.0976 | 27.6 | 0.025 | 0.371 | yes | yes |
| high_depth_complexity | 3 | depth | 8 | 8 | symmetric | 0.9761 | 145.4 | 0.046 | 0.320 | yes |  |
| high_depth_complexity | 3 | depth | 8 | 16 | coarse_near | 0.9739 | 158.7 | 0.048 | 0.319 | yes |  |
| high_depth_complexity | 3 | depth | 8 | 48 | coarse_near | 0.9739 | 158.7 | 0.047 | 0.319 | yes |  |
| high_depth_complexity | 3 | depth | 16 | 8 | coarse_far | 0.9760 | 145.8 | 0.046 | 0.320 | yes |  |
| high_depth_complexity | 3 | depth | 16 | 16 | symmetric | 0.9738 | 159.0 | 0.047 | 0.319 | yes |  |
| high_depth_complexity | 3 | depth | 16 | 48 | coarse_near | 0.9738 | 159.0 | 0.047 | 0.319 | yes |  |
| high_depth_complexity | 3 | depth | 48 | 8 | coarse_far | 0.9760 | 145.8 | 0.046 | 0.320 | yes | yes |
| high_depth_complexity | 3 | depth | 48 | 16 | coarse_far | 0.9738 | 159.0 | 0.047 | 0.319 | yes | yes |
| high_depth_complexity | 3 | depth | 48 | 48 | symmetric | 0.9738 | 159.0 | 0.047 | 0.319 | yes |  |
| high_depth_complexity | 4 | leaf | 1 | 1 | symmetric | 0.9897 | 159.0 | 0.064 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 1 | 2 | coarse_far | 0.9897 | 159.0 | 0.054 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 1 | 4 | coarse_far | 0.9897 | 159.0 | 0.051 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 1 | 8 | coarse_far | 0.9942 | 112.8 | 0.043 | 0.153 | yes |  |
| high_depth_complexity | 4 | leaf | 1 | 16 | coarse_far | 0.9996 | 66.6 | 0.036 | 0.157 | yes |  |
| high_depth_complexity | 4 | leaf | 2 | 1 | coarse_near | 0.9897 | 159.0 | 0.056 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 2 | 2 | symmetric | 0.9897 | 159.0 | 0.050 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 2 | 4 | coarse_far | 0.9897 | 159.0 | 0.048 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 2 | 8 | coarse_far | 0.9942 | 112.8 | 0.041 | 0.153 | yes |  |
| high_depth_complexity | 4 | leaf | 2 | 16 | coarse_far | 0.9996 | 66.6 | 0.033 | 0.157 | yes |  |
| high_depth_complexity | 4 | leaf | 4 | 1 | coarse_near | 0.9897 | 159.0 | 0.055 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 4 | 2 | coarse_near | 0.9897 | 159.0 | 0.049 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 4 | 4 | symmetric | 0.9897 | 159.0 | 0.047 | 0.149 | yes | yes |
| high_depth_complexity | 4 | leaf | 4 | 8 | coarse_far | 0.9942 | 112.8 | 0.039 | 0.153 | yes | yes |
| high_depth_complexity | 4 | leaf | 4 | 16 | coarse_far | 0.9996 | 66.6 | 0.032 | 0.157 | yes | yes |
| high_depth_complexity | 4 | leaf | 8 | 1 | coarse_near | 0.9941 | 141.2 | 0.053 | 0.148 | yes |  |
| high_depth_complexity | 4 | leaf | 8 | 2 | coarse_near | 0.9941 | 141.2 | 0.047 | 0.148 | yes |  |
| high_depth_complexity | 4 | leaf | 8 | 4 | coarse_near | 0.9941 | 141.2 | 0.045 | 0.148 | yes | yes |
| high_depth_complexity | 4 | leaf | 8 | 8 | symmetric | 0.9986 | 95.0 | 0.037 | 0.152 | yes | yes |
| high_depth_complexity | 4 | leaf | 8 | 16 | coarse_far | 1.0040 | 48.8 | 0.029 | 0.156 | yes | yes |
| high_depth_complexity | 4 | leaf | 16 | 16 | symmetric | 1.0090 | 31.0 | 0.026 | 0.156 | yes | yes |
| high_depth_complexity | 4 | leaf | 16 | 32 | coarse_far | 1.0896 | 20.2 | 0.023 | 0.217 | yes | yes |
| high_depth_complexity | 4 | leaf | 32 | 16 | coarse_near | 1.0520 | 27.2 | 0.025 | 0.150 | yes |  |
| high_depth_complexity | 4 | leaf | 32 | 32 | symmetric | 1.1326 | 16.4 | 0.022 | 0.210 | yes | yes |
| high_depth_complexity | 4 | depth | 4 | 4 | symmetric | 1.0492 | 27.3 | 0.025 | 0.189 | yes | yes |
| high_depth_complexity | 4 | depth | 4 | 8 | coarse_near | 0.9968 | 112.6 | 0.041 | 0.149 | yes |  |
| high_depth_complexity | 4 | depth | 8 | 8 | symmetric | 0.9908 | 144.8 | 0.046 | 0.150 | yes |  |
| high_depth_complexity | 4 | depth | 8 | 16 | coarse_near | 0.9897 | 159.0 | 0.048 | 0.149 | yes |  |
| high_depth_complexity | 4 | depth | 8 | 48 | coarse_near | 0.9897 | 159.0 | 0.047 | 0.149 | yes | yes |
| high_depth_complexity | 4 | depth | 16 | 8 | coarse_far | 0.9908 | 144.8 | 0.046 | 0.150 | yes | yes |
| high_depth_complexity | 4 | depth | 16 | 16 | symmetric | 0.9897 | 159.0 | 0.047 | 0.149 | yes |  |
| high_depth_complexity | 4 | depth | 16 | 48 | coarse_near | 0.9897 | 159.0 | 0.047 | 0.149 | yes |  |
| high_depth_complexity | 4 | depth | 48 | 8 | coarse_far | 0.9908 | 144.8 | 0.046 | 0.150 | yes |  |
| high_depth_complexity | 4 | depth | 48 | 16 | coarse_far | 0.9897 | 159.0 | 0.047 | 0.149 | yes |  |
| high_depth_complexity | 4 | depth | 48 | 48 | symmetric | 0.9897 | 159.0 | 0.047 | 0.149 | yes |  |
| high_depth_complexity | 5 | leaf | 1 | 1 | symmetric | 0.9962 | 159.0 | 0.064 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 1 | 2 | coarse_far | 0.9962 | 159.0 | 0.054 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 1 | 4 | coarse_far | 0.9962 | 159.0 | 0.051 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 1 | 8 | coarse_far | 0.9976 | 113.3 | 0.044 | 0.050 | yes |  |
| high_depth_complexity | 5 | leaf | 1 | 16 | coarse_far | 0.9996 | 67.6 | 0.036 | 0.052 | yes |  |
| high_depth_complexity | 5 | leaf | 2 | 1 | coarse_near | 0.9962 | 159.0 | 0.055 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 2 | 2 | symmetric | 0.9962 | 159.0 | 0.050 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 2 | 4 | coarse_far | 0.9962 | 159.0 | 0.048 | 0.049 | yes | yes |
| high_depth_complexity | 5 | leaf | 2 | 8 | coarse_far | 0.9976 | 113.3 | 0.041 | 0.050 | yes | yes |
| high_depth_complexity | 5 | leaf | 2 | 16 | coarse_far | 0.9996 | 67.6 | 0.033 | 0.052 | yes | yes |
| high_depth_complexity | 5 | leaf | 4 | 1 | coarse_near | 0.9962 | 159.0 | 0.055 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 4 | 2 | coarse_near | 0.9962 | 159.0 | 0.049 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 4 | 4 | symmetric | 0.9962 | 159.0 | 0.047 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 4 | 8 | coarse_far | 0.9976 | 113.2 | 0.039 | 0.050 | yes | yes |
| high_depth_complexity | 5 | leaf | 4 | 16 | coarse_far | 0.9996 | 67.5 | 0.032 | 0.052 | yes | yes |
| high_depth_complexity | 5 | leaf | 8 | 8 | symmetric | 0.9992 | 95.0 | 0.037 | 0.050 | yes | yes |
| high_depth_complexity | 5 | leaf | 8 | 16 | coarse_far | 1.0011 | 49.3 | 0.029 | 0.052 | yes | yes |
| high_depth_complexity | 5 | leaf | 16 | 16 | symmetric | 1.0028 | 31.0 | 0.026 | 0.052 | yes | yes |
| high_depth_complexity | 5 | leaf | 16 | 32 | coarse_far | 1.0264 | 20.8 | 0.023 | 0.073 | yes | yes |
| high_depth_complexity | 5 | leaf | 32 | 16 | coarse_near | 1.0137 | 27.6 | 0.025 | 0.051 | yes | yes |
| high_depth_complexity | 5 | leaf | 32 | 32 | symmetric | 1.0373 | 17.3 | 0.022 | 0.072 | yes | yes |
| high_depth_complexity | 5 | depth | 4 | 4 | symmetric | 1.0176 | 27.4 | 0.025 | 0.065 | yes | yes |
| high_depth_complexity | 5 | depth | 8 | 8 | symmetric | 0.9965 | 141.7 | 0.045 | 0.049 | yes |  |
| high_depth_complexity | 5 | depth | 8 | 16 | coarse_near | 0.9962 | 157.2 | 0.047 | 0.049 | yes | yes |
| high_depth_complexity | 5 | depth | 8 | 48 | coarse_near | 0.9962 | 157.2 | 0.047 | 0.049 | yes |  |
| high_depth_complexity | 5 | depth | 16 | 8 | coarse_far | 0.9965 | 143.5 | 0.045 | 0.049 | yes |  |
| high_depth_complexity | 5 | depth | 16 | 16 | symmetric | 0.9962 | 159.0 | 0.047 | 0.049 | yes |  |
| high_depth_complexity | 5 | depth | 16 | 48 | coarse_near | 0.9962 | 159.0 | 0.049 | 0.049 | yes |  |
| high_depth_complexity | 5 | depth | 48 | 8 | coarse_far | 0.9965 | 143.5 | 0.045 | 0.049 | yes | yes |
| high_depth_complexity | 5 | depth | 48 | 16 | coarse_far | 0.9962 | 159.0 | 0.047 | 0.049 | yes |  |
| high_depth_complexity | 5 | depth | 48 | 48 | symmetric | 0.9962 | 159.0 | 0.047 | 0.049 | yes | yes |

Only Pareto-front rows are listed (full table: pareto.csv).

**Pareto gate:** FAIL: no coarse-far setting stays within 1 % of the symmetric default C/C_SAH with >= 20 % fewer nodes or less build time on >= 2 shells for both the bunny and a contrast mesh (high_depth_complexity 3/6 shells).

## 4. Not covered

- Other root families: unavailable (the sweep builds only the labeller's axis-aligned view-optimal root); never substituted.
- occlusion-camera-motion-cost (camera-path near/far flip cost): not built.
