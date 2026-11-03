# Depth budget sweep report

Command: `C:\Users\Gica\Github_Clones\NOSP-\build\bin\nosp_depth_budget_sweep.exe --mesh elongated_diagonal --shells 0.4,0.6,1,2,4,8 --directions 256 --mode both --report --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\07_asymmetric_split_depth\full\01_sweep\sweep\elongated_diagonal`

Generated from the CSV tables below; every verdict sentence is computed, none is typed by hand.

## 1. Far-share pre-gate

| mesh | views | median f |
|---|---|---|
| elongated_diagonal | 1536 | 0.1910 |

FAIL: occlusion does not leave the far side idle (median f <= 0.2 required on the bunny and on >= 1 contrast mesh; not met. The equal-budget gate still runs on its own.

## 2. Mode A: labelled plane levels (dNear x dFar)

### elongated_diagonal, shell 0 (scale 0.4)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9851 | 0.9829 | 0.9811 | 0.9800 |
| 1 | 0.9810 | 0.9788 | 0.9770 | 0.9758 |
| 2 | 0.9707 | 0.9685 | 0.9667 | 0.9655 |
| 3 | 0.9703 | 0.9681 | 0.9663 | 0.9651 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0025 | 1.0003 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0076 |
| 2 | 0.9911 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 0.9911 | 0.9979 | 1.0000 | 1.0000 |

### elongated_diagonal, shell 1 (scale 0.6)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9865 | 0.9858 | 0.9857 | 0.9856 |
| 1 | 0.9830 | 0.9823 | 0.9822 | 0.9821 |
| 2 | 0.9789 | 0.9783 | 0.9782 | 0.9780 |
| 3 | 0.9788 | 0.9781 | 0.9780 | 0.9778 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0030 | 1.0027 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0009 |
| 2 | 0.9969 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 0.9968 | 0.9991 | 1.0000 | 1.0000 |

### elongated_diagonal, shell 2 (scale 1)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9885 | 0.9885 | 0.9883 | 0.9882 |
| 1 | 0.9863 | 0.9863 | 0.9861 | 0.9860 |
| 2 | 0.9842 | 0.9842 | 0.9840 | 0.9839 |
| 3 | 0.9840 | 0.9840 | 0.9838 | 0.9837 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0014 | 1.0011 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0011 |
| 2 | 0.9983 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 0.9983 | 0.9992 | 1.0000 | 1.0000 |

### elongated_diagonal, shell 3 (scale 2)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9915 | 0.9911 | 0.9901 | 0.9901 |
| 1 | 0.9899 | 0.9896 | 0.9886 | 0.9886 |
| 2 | 0.9880 | 0.9876 | 0.9867 | 0.9866 |
| 3 | 0.9879 | 0.9875 | 0.9865 | 0.9865 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0010 |
| 2 | 0.9988 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 0.9989 | 1.0000 | 1.0000 | 1.0000 |

### elongated_diagonal, shell 4 (scale 4)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9958 | 0.9946 | 0.9938 | 0.9937 |
| 1 | 0.9943 | 0.9931 | 0.9923 | 0.9922 |
| 2 | 0.9933 | 0.9921 | 0.9913 | 0.9912 |
| 3 | 0.9931 | 0.9920 | 0.9911 | 0.9910 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0005 | 1.0005 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0001 |
| 2 | 1.0002 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 1.0003 | 1.0001 | 1.0000 | 1.0000 |

### elongated_diagonal, shell 5 (scale 8)

Mean C / C_SAH (rows = dNear, columns = dFar):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 0.9975 | 0.9968 | 0.9964 | 0.9964 |
| 1 | 0.9968 | 0.9961 | 0.9957 | 0.9957 |
| 2 | 0.9963 | 0.9956 | 0.9953 | 0.9952 |
| 3 | 0.9963 | 0.9956 | 0.9952 | 0.9952 |

Mean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):

| dNear \ dFar | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0003 | 1.0004 |
| 1 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 2 | 1.0003 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 1.0004 | 1.0000 | 1.0000 | 1.0000 |

**Mode A decision gate:** NOT USEFUL: no asymmetric setting beats its equal-budget symmetric reference by >= 1 % on >= 2 shells for both the bunny and a contrast mesh (elongated_diagonal 0/6 shells).

## 3. Mode B: SAH granularity per side, Pareto readout

| mesh | shell | kind | near | far | role | C/C_SAH | nodes | build ms | f | front(nodes) | front(ms) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| elongated_diagonal | 0 | leaf | 2 | 2 | symmetric | 0.9757 | 290.7 | 0.090 | 0.360 | yes | yes |
| elongated_diagonal | 0 | leaf | 2 | 4 | coarse_far | 0.9798 | 240.9 | 0.082 | 0.363 | yes | yes |
| elongated_diagonal | 0 | leaf | 2 | 8 | coarse_far | 1.0226 | 190.1 | 0.073 | 0.388 | yes |  |
| elongated_diagonal | 0 | leaf | 4 | 4 | symmetric | 0.9851 | 194.0 | 0.075 | 0.361 | yes |  |
| elongated_diagonal | 0 | leaf | 4 | 8 | coarse_far | 1.0279 | 143.2 | 0.066 | 0.387 | yes | yes |
| elongated_diagonal | 0 | leaf | 8 | 8 | symmetric | 1.0964 | 94.9 | 0.058 | 0.363 | yes | yes |
| elongated_diagonal | 0 | leaf | 8 | 16 | coarse_far | 1.2273 | 64.3 | 0.050 | 0.430 | yes | yes |
| elongated_diagonal | 0 | leaf | 16 | 16 | symmetric | 1.4384 | 35.2 | 0.042 | 0.369 | yes | yes |
| elongated_diagonal | 0 | leaf | 16 | 32 | coarse_far | 1.6734 | 26.9 | 0.039 | 0.455 | yes | yes |
| elongated_diagonal | 0 | leaf | 32 | 32 | symmetric | 2.0479 | 19.1 | 0.035 | 0.374 | yes | yes |
| elongated_diagonal | 0 | depth | 4 | 4 | symmetric | 1.4545 | 30.9 | 0.040 | 0.377 | yes | yes |
| elongated_diagonal | 0 | depth | 8 | 8 | symmetric | 0.9851 | 194.0 | 0.077 | 0.361 | yes |  |
| elongated_diagonal | 0 | depth | 8 | 16 | coarse_near | 0.9851 | 194.0 | 0.075 | 0.361 | yes |  |
| elongated_diagonal | 0 | depth | 8 | 48 | coarse_near | 0.9851 | 194.0 | 0.073 | 0.361 | yes |  |
| elongated_diagonal | 0 | depth | 16 | 4 | coarse_far | 1.1769 | 109.9 | 0.055 | 0.459 |  | yes |
| elongated_diagonal | 0 | depth | 16 | 8 | coarse_far | 0.9851 | 194.0 | 0.075 | 0.361 | yes |  |
| elongated_diagonal | 0 | depth | 16 | 16 | symmetric | 0.9851 | 194.0 | 0.074 | 0.361 | yes |  |
| elongated_diagonal | 0 | depth | 16 | 48 | coarse_near | 0.9851 | 194.0 | 0.073 | 0.361 | yes |  |
| elongated_diagonal | 0 | depth | 48 | 8 | coarse_far | 0.9851 | 194.0 | 0.075 | 0.361 | yes |  |
| elongated_diagonal | 0 | depth | 48 | 16 | coarse_far | 0.9851 | 194.0 | 0.073 | 0.361 | yes |  |
| elongated_diagonal | 0 | depth | 48 | 48 | symmetric | 0.9851 | 194.0 | 0.073 | 0.361 | yes | yes |
| elongated_diagonal | 1 | leaf | 2 | 2 | symmetric | 0.9762 | 290.1 | 0.088 | 0.330 | yes | yes |
| elongated_diagonal | 1 | leaf | 2 | 4 | coarse_far | 0.9802 | 240.4 | 0.082 | 0.333 | yes | yes |
| elongated_diagonal | 1 | leaf | 2 | 8 | coarse_far | 1.0155 | 190.3 | 0.073 | 0.355 | yes | yes |
| elongated_diagonal | 1 | leaf | 4 | 4 | symmetric | 0.9865 | 192.4 | 0.075 | 0.331 | yes |  |
| elongated_diagonal | 1 | leaf | 4 | 8 | coarse_far | 1.0217 | 142.3 | 0.065 | 0.353 | yes | yes |
| elongated_diagonal | 1 | leaf | 8 | 8 | symmetric | 1.0838 | 94.5 | 0.058 | 0.333 | yes | yes |
| elongated_diagonal | 1 | leaf | 8 | 16 | coarse_far | 1.1936 | 64.6 | 0.050 | 0.392 | yes | yes |
| elongated_diagonal | 1 | leaf | 8 | 32 | coarse_far | 1.3777 | 56.4 | 0.046 | 0.469 | yes | yes |
| elongated_diagonal | 1 | leaf | 16 | 16 | symmetric | 1.3800 | 35.5 | 0.042 | 0.341 | yes | yes |
| elongated_diagonal | 1 | leaf | 16 | 32 | coarse_far | 1.5641 | 27.2 | 0.039 | 0.416 | yes | yes |
| elongated_diagonal | 1 | leaf | 32 | 16 | coarse_near | 1.6746 | 27.5 | 0.038 | 0.283 |  | yes |
| elongated_diagonal | 1 | leaf | 32 | 32 | symmetric | 1.8586 | 19.2 | 0.035 | 0.352 | yes | yes |
| elongated_diagonal | 1 | depth | 4 | 4 | symmetric | 1.4188 | 30.9 | 0.040 | 0.348 | yes | yes |
| elongated_diagonal | 1 | depth | 8 | 8 | symmetric | 0.9865 | 192.3 | 0.076 | 0.331 | yes |  |
| elongated_diagonal | 1 | depth | 8 | 16 | coarse_near | 0.9865 | 192.4 | 0.074 | 0.331 | yes |  |
| elongated_diagonal | 1 | depth | 8 | 48 | coarse_near | 0.9865 | 192.4 | 0.073 | 0.331 | yes |  |
| elongated_diagonal | 1 | depth | 16 | 4 | coarse_far | 1.1521 | 109.8 | 0.055 | 0.420 |  | yes |
| elongated_diagonal | 1 | depth | 16 | 8 | coarse_far | 0.9865 | 192.3 | 0.074 | 0.331 | yes |  |
| elongated_diagonal | 1 | depth | 16 | 16 | symmetric | 0.9865 | 192.4 | 0.073 | 0.331 | yes |  |
| elongated_diagonal | 1 | depth | 16 | 48 | coarse_near | 0.9865 | 192.4 | 0.073 | 0.331 | yes |  |
| elongated_diagonal | 1 | depth | 48 | 8 | coarse_far | 0.9865 | 192.3 | 0.074 | 0.331 | yes |  |
| elongated_diagonal | 1 | depth | 48 | 16 | coarse_far | 0.9865 | 192.4 | 0.073 | 0.331 | yes |  |
| elongated_diagonal | 1 | depth | 48 | 48 | symmetric | 0.9865 | 192.4 | 0.073 | 0.331 | yes | yes |
| elongated_diagonal | 2 | leaf | 2 | 2 | symmetric | 0.9804 | 289.4 | 0.085 | 0.261 | yes | yes |
| elongated_diagonal | 2 | leaf | 2 | 4 | coarse_far | 0.9834 | 242.5 | 0.078 | 0.263 | yes | yes |
| elongated_diagonal | 2 | leaf | 4 | 2 | coarse_near | 0.9855 | 238.3 | 0.079 | 0.259 | yes |  |
| elongated_diagonal | 2 | leaf | 4 | 4 | symmetric | 0.9885 | 191.4 | 0.071 | 0.262 | yes |  |
| elongated_diagonal | 2 | leaf | 4 | 8 | coarse_far | 1.0159 | 143.7 | 0.063 | 0.281 | yes | yes |
| elongated_diagonal | 2 | leaf | 8 | 4 | coarse_near | 1.0373 | 141.8 | 0.064 | 0.250 | yes |  |
| elongated_diagonal | 2 | leaf | 8 | 8 | symmetric | 1.0646 | 94.1 | 0.055 | 0.268 | yes | yes |
| elongated_diagonal | 2 | leaf | 8 | 16 | coarse_far | 1.1519 | 65.7 | 0.048 | 0.321 | yes | yes |
| elongated_diagonal | 2 | leaf | 16 | 8 | coarse_near | 1.2029 | 63.8 | 0.048 | 0.238 | yes | yes |
| elongated_diagonal | 2 | leaf | 16 | 16 | symmetric | 1.2902 | 35.3 | 0.040 | 0.288 | yes | yes |
| elongated_diagonal | 2 | leaf | 16 | 32 | coarse_far | 1.4375 | 27.6 | 0.037 | 0.358 | yes | yes |
| elongated_diagonal | 2 | leaf | 32 | 16 | coarse_near | 1.5096 | 26.8 | 0.036 | 0.248 | yes | yes |
| elongated_diagonal | 2 | leaf | 32 | 32 | symmetric | 1.6569 | 19.0 | 0.033 | 0.312 | yes | yes |
| elongated_diagonal | 2 | depth | 4 | 4 | symmetric | 1.3343 | 31.0 | 0.039 | 0.287 | yes | yes |
| elongated_diagonal | 2 | depth | 8 | 8 | symmetric | 0.9885 | 191.4 | 0.073 | 0.262 | yes |  |
| elongated_diagonal | 2 | depth | 8 | 16 | coarse_near | 0.9885 | 191.4 | 0.071 | 0.262 | yes |  |
| elongated_diagonal | 2 | depth | 8 | 48 | coarse_near | 0.9885 | 191.4 | 0.070 | 0.262 | yes |  |
| elongated_diagonal | 2 | depth | 16 | 8 | coarse_far | 0.9885 | 191.4 | 0.070 | 0.262 | yes |  |
| elongated_diagonal | 2 | depth | 16 | 16 | symmetric | 0.9885 | 191.4 | 0.072 | 0.262 | yes |  |
| elongated_diagonal | 2 | depth | 16 | 48 | coarse_near | 0.9885 | 191.4 | 0.069 | 0.262 | yes |  |
| elongated_diagonal | 2 | depth | 48 | 4 | coarse_far | 1.1096 | 113.9 | 0.054 | 0.339 |  | yes |
| elongated_diagonal | 2 | depth | 48 | 8 | coarse_far | 0.9885 | 191.4 | 0.070 | 0.262 | yes |  |
| elongated_diagonal | 2 | depth | 48 | 16 | coarse_far | 0.9885 | 191.4 | 0.069 | 0.262 | yes |  |
| elongated_diagonal | 2 | depth | 48 | 48 | symmetric | 0.9885 | 191.4 | 0.069 | 0.262 | yes | yes |
| elongated_diagonal | 3 | leaf | 2 | 2 | symmetric | 0.9870 | 289.0 | 0.083 | 0.144 | yes | yes |
| elongated_diagonal | 3 | leaf | 2 | 4 | coarse_far | 0.9888 | 242.1 | 0.077 | 0.146 | yes | yes |
| elongated_diagonal | 3 | leaf | 4 | 2 | coarse_near | 0.9897 | 237.2 | 0.076 | 0.144 | yes | yes |
| elongated_diagonal | 3 | leaf | 4 | 4 | symmetric | 0.9915 | 190.4 | 0.068 | 0.146 | yes |  |
| elongated_diagonal | 3 | leaf | 4 | 8 | coarse_far | 1.0062 | 143.5 | 0.061 | 0.158 | yes | yes |
| elongated_diagonal | 3 | leaf | 8 | 4 | coarse_near | 1.0131 | 140.9 | 0.061 | 0.142 | yes |  |
| elongated_diagonal | 3 | leaf | 8 | 8 | symmetric | 1.0279 | 94.0 | 0.053 | 0.154 | yes | yes |
| elongated_diagonal | 3 | leaf | 8 | 16 | coarse_far | 1.0765 | 65.9 | 0.046 | 0.191 | yes | yes |
| elongated_diagonal | 3 | leaf | 16 | 8 | coarse_near | 1.0914 | 63.5 | 0.046 | 0.145 | yes | yes |
| elongated_diagonal | 3 | leaf | 16 | 16 | symmetric | 1.1400 | 35.4 | 0.039 | 0.181 | yes | yes |
| elongated_diagonal | 3 | leaf | 16 | 32 | coarse_far | 1.2211 | 27.7 | 0.036 | 0.233 | yes | yes |
| elongated_diagonal | 3 | leaf | 32 | 16 | coarse_near | 1.2444 | 26.8 | 0.035 | 0.166 | yes | yes |
| elongated_diagonal | 3 | leaf | 32 | 32 | symmetric | 1.3256 | 19.1 | 0.032 | 0.215 | yes | yes |
| elongated_diagonal | 3 | depth | 4 | 4 | symmetric | 1.1617 | 31.0 | 0.037 | 0.183 | yes | yes |
| elongated_diagonal | 3 | depth | 8 | 8 | symmetric | 0.9915 | 190.4 | 0.070 | 0.146 | yes |  |
| elongated_diagonal | 3 | depth | 8 | 16 | coarse_near | 0.9915 | 190.4 | 0.068 | 0.146 | yes |  |
| elongated_diagonal | 3 | depth | 8 | 48 | coarse_near | 0.9915 | 190.4 | 0.067 | 0.146 | yes |  |
| elongated_diagonal | 3 | depth | 16 | 8 | coarse_far | 0.9915 | 190.4 | 0.068 | 0.146 | yes |  |
| elongated_diagonal | 3 | depth | 16 | 16 | symmetric | 0.9915 | 190.4 | 0.067 | 0.146 | yes |  |
| elongated_diagonal | 3 | depth | 16 | 48 | coarse_near | 0.9915 | 190.4 | 0.066 | 0.146 | yes | yes |
| elongated_diagonal | 3 | depth | 48 | 4 | coarse_far | 1.0591 | 114.1 | 0.052 | 0.198 |  | yes |
| elongated_diagonal | 3 | depth | 48 | 8 | coarse_far | 0.9915 | 190.4 | 0.067 | 0.146 | yes |  |
| elongated_diagonal | 3 | depth | 48 | 16 | coarse_far | 0.9915 | 190.4 | 0.067 | 0.146 | yes |  |
| elongated_diagonal | 3 | depth | 48 | 48 | symmetric | 0.9915 | 190.4 | 0.067 | 0.146 | yes |  |
| elongated_diagonal | 4 | leaf | 2 | 2 | symmetric | 0.9946 | 286.8 | 0.085 | 0.055 | yes | yes |
| elongated_diagonal | 4 | leaf | 2 | 4 | coarse_far | 0.9952 | 236.8 | 0.076 | 0.055 |  | yes |
| elongated_diagonal | 4 | leaf | 4 | 2 | coarse_near | 0.9952 | 234.4 | 0.077 | 0.055 | yes | yes |
| elongated_diagonal | 4 | leaf | 4 | 4 | symmetric | 0.9958 | 184.4 | 0.069 | 0.055 | yes |  |
| elongated_diagonal | 4 | leaf | 4 | 8 | coarse_far | 1.0014 | 139.8 | 0.061 | 0.060 | yes | yes |
| elongated_diagonal | 4 | leaf | 8 | 4 | coarse_near | 1.0022 | 138.2 | 0.061 | 0.055 | yes | yes |
| elongated_diagonal | 4 | leaf | 8 | 8 | symmetric | 1.0077 | 93.6 | 0.053 | 0.060 | yes | yes |
| elongated_diagonal | 4 | leaf | 8 | 16 | coarse_far | 1.0229 | 65.9 | 0.047 | 0.074 | yes | yes |
| elongated_diagonal | 4 | leaf | 16 | 8 | coarse_near | 1.0260 | 65.3 | 0.046 | 0.059 | yes | yes |
| elongated_diagonal | 4 | leaf | 16 | 16 | symmetric | 1.0411 | 37.6 | 0.039 | 0.073 | yes | yes |
| elongated_diagonal | 4 | leaf | 16 | 32 | coarse_far | 1.0657 | 29.5 | 0.036 | 0.094 | yes | yes |
| elongated_diagonal | 4 | leaf | 32 | 16 | coarse_near | 1.0705 | 28.7 | 0.036 | 0.071 | yes | yes |
| elongated_diagonal | 4 | leaf | 32 | 32 | symmetric | 1.0951 | 20.7 | 0.033 | 0.091 | yes | yes |
| elongated_diagonal | 4 | depth | 4 | 4 | symmetric | 1.0546 | 31.0 | 0.037 | 0.076 | yes | yes |
| elongated_diagonal | 4 | depth | 8 | 8 | symmetric | 0.9958 | 184.4 | 0.069 | 0.055 | yes |  |
| elongated_diagonal | 4 | depth | 8 | 16 | coarse_near | 0.9958 | 184.4 | 0.068 | 0.055 | yes |  |
| elongated_diagonal | 4 | depth | 8 | 48 | coarse_near | 0.9958 | 184.4 | 0.067 | 0.055 | yes |  |
| elongated_diagonal | 4 | depth | 16 | 8 | coarse_far | 0.9958 | 184.4 | 0.067 | 0.055 | yes |  |
| elongated_diagonal | 4 | depth | 16 | 16 | symmetric | 0.9958 | 184.4 | 0.067 | 0.055 | yes |  |
| elongated_diagonal | 4 | depth | 16 | 48 | coarse_near | 0.9958 | 184.4 | 0.066 | 0.055 | yes |  |
| elongated_diagonal | 4 | depth | 48 | 4 | coarse_far | 1.0211 | 109.5 | 0.052 | 0.078 |  | yes |
| elongated_diagonal | 4 | depth | 48 | 8 | coarse_far | 0.9958 | 184.4 | 0.066 | 0.055 | yes |  |
| elongated_diagonal | 4 | depth | 48 | 16 | coarse_far | 0.9958 | 184.4 | 0.066 | 0.055 | yes | yes |
| elongated_diagonal | 4 | depth | 48 | 48 | symmetric | 0.9958 | 184.4 | 0.066 | 0.055 | yes |  |
| elongated_diagonal | 5 | leaf | 2 | 2 | symmetric | 0.9973 | 286.5 | 0.086 | 0.013 | yes | yes |
| elongated_diagonal | 5 | leaf | 2 | 4 | coarse_far | 0.9973 | 236.9 | 0.078 | 0.013 | yes | yes |
| elongated_diagonal | 5 | leaf | 4 | 2 | coarse_near | 0.9974 | 233.6 | 0.077 | 0.013 | yes | yes |
| elongated_diagonal | 5 | leaf | 8 | 4 | coarse_near | 0.9986 | 137.3 | 0.062 | 0.013 | yes | yes |
| elongated_diagonal | 5 | leaf | 8 | 8 | symmetric | 0.9998 | 94.1 | 0.054 | 0.014 | yes | yes |
| elongated_diagonal | 5 | leaf | 8 | 16 | coarse_far | 1.0036 | 67.2 | 0.047 | 0.018 | yes | yes |
| elongated_diagonal | 5 | leaf | 16 | 8 | coarse_near | 1.0036 | 65.0 | 0.047 | 0.014 | yes | yes |
| elongated_diagonal | 5 | leaf | 16 | 16 | symmetric | 1.0075 | 38.1 | 0.040 | 0.018 | yes | yes |
| elongated_diagonal | 5 | leaf | 32 | 16 | coarse_near | 1.0137 | 29.2 | 0.037 | 0.018 | yes | yes |
| elongated_diagonal | 5 | leaf | 32 | 32 | symmetric | 1.0203 | 20.9 | 0.033 | 0.024 | yes | yes |
| elongated_diagonal | 5 | depth | 4 | 4 | symmetric | 1.0105 | 30.1 | 0.037 | 0.019 | yes | yes |
| elongated_diagonal | 5 | depth | 8 | 8 | symmetric | 0.9975 | 183.9 | 0.069 | 0.013 | yes |  |
| elongated_diagonal | 5 | depth | 16 | 48 | coarse_near | 0.9975 | 184.0 | 0.067 | 0.013 |  | yes |

Only Pareto-front rows are listed (full table: pareto.csv).

**Pareto gate:** FAIL: no coarse-far setting stays within 1 % of the symmetric default C/C_SAH with >= 20 % fewer nodes or less build time on >= 2 shells for both the bunny and a contrast mesh (elongated_diagonal 2/6 shells).

## 4. Not covered

- Other root families: unavailable (the sweep builds only the labeller's axis-aligned view-optimal root); never substituted.
- occlusion-camera-motion-cost (camera-path near/far flip cost): not built.
