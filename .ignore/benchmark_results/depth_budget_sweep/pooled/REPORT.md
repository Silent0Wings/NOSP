# Depth budget sweep report

Command: `C:\Users\Gica\Github_Clones\NOSP-\build\bin\nosp_depth_budget_sweep.exe --out .ignore/benchmark_results/depth_budget_sweep/pooled --pareto-from playground/_output/07_asymmetric_split_depth/full/01_sweep/sweep/bunny/rows_b.csv,playground/_output/07_asymmetric_split_depth/full/01_sweep/sweep/elongated_diagonal/rows_b.csv,playground/_output/07_asymmetric_split_depth/full/01_sweep/sweep/high_depth_complexity/rows_b.csv --report-from playground/_output/07_asymmetric_split_depth/full/01_sweep/sweep/bunny,playground/_output/07_asymmetric_split_depth/full/01_sweep/sweep/elongated_diagonal,playground/_output/07_asymmetric_split_depth/full/01_sweep/sweep/high_depth_complexity`

Generated from the CSV tables below; every verdict sentence is computed, none is typed by hand.

## 1. Far-share pre-gate

| mesh | views | median f |
|---|---|---|
| bunny | 1536 | 0.2085 |
| elongated_diagonal | 1536 | 0.1910 |
| high_depth_complexity | 1536 | 0.1528 |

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

**Mode A decision gate:** NOT USEFUL: no asymmetric setting beats its equal-budget symmetric reference by >= 1 % on >= 2 shells for both the bunny and a contrast mesh (bunny 0/6 shells; elongated_diagonal 0/6 shells; high_depth_complexity 0/6 shells).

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
| high_depth_complexity | 0 | leaf | 1 | 8 | coarse_far | 0.9485 | 116.5 | 0.046 | 0.353 | yes |  |
| high_depth_complexity | 0 | leaf | 1 | 16 | coarse_far | 0.9607 | 73.9 | 0.038 | 0.359 | yes |  |
| high_depth_complexity | 0 | leaf | 2 | 8 | coarse_far | 0.9485 | 116.5 | 0.043 | 0.353 | yes |  |
| high_depth_complexity | 0 | leaf | 2 | 16 | coarse_far | 0.9607 | 73.9 | 0.035 | 0.359 | yes |  |
| high_depth_complexity | 0 | leaf | 4 | 8 | coarse_far | 0.9485 | 116.5 | 0.041 | 0.353 | yes | yes |
| high_depth_complexity | 0 | leaf | 4 | 16 | coarse_far | 0.9607 | 73.9 | 0.034 | 0.359 | yes | yes |
| high_depth_complexity | 0 | leaf | 8 | 16 | coarse_far | 0.9818 | 52.5 | 0.031 | 0.353 | yes | yes |
| high_depth_complexity | 0 | leaf | 16 | 16 | symmetric | 1.0062 | 31.0 | 0.028 | 0.346 | yes | yes |
| high_depth_complexity | 0 | leaf | 16 | 32 | coarse_far | 1.1689 | 22.0 | 0.025 | 0.419 | yes | yes |
| high_depth_complexity | 0 | leaf | 32 | 32 | symmetric | 1.4389 | 17.4 | 0.023 | 0.343 | yes | yes |
| high_depth_complexity | 0 | depth | 4 | 4 | symmetric | 1.0408 | 29.4 | 0.027 | 0.373 | yes | yes |
| high_depth_complexity | 0 | depth | 8 | 8 | symmetric | 0.9395 | 147.5 | 0.047 | 0.348 | yes |  |
| high_depth_complexity | 0 | depth | 8 | 16 | coarse_near | 0.9382 | 158.5 | 0.048 | 0.347 | yes |  |
| high_depth_complexity | 0 | depth | 8 | 48 | coarse_near | 0.9382 | 158.5 | 0.047 | 0.347 | yes | yes |
| high_depth_complexity | 0 | depth | 16 | 8 | coarse_far | 0.9395 | 148.0 | 0.046 | 0.348 |  | yes |
| high_depth_complexity | 1 | leaf | 1 | 1 | symmetric | 0.9469 | 159.0 | 0.067 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 1 | 2 | coarse_far | 0.9469 | 159.0 | 0.055 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 1 | 4 | coarse_far | 0.9469 | 159.0 | 0.051 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 1 | 8 | coarse_far | 0.9598 | 114.5 | 0.045 | 0.447 | yes |  |
| high_depth_complexity | 1 | leaf | 1 | 16 | coarse_far | 0.9753 | 69.9 | 0.038 | 0.455 | yes |  |
| high_depth_complexity | 1 | leaf | 2 | 1 | coarse_near | 0.9469 | 159.0 | 0.057 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 2 | 2 | symmetric | 0.9469 | 159.0 | 0.050 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 2 | 4 | coarse_far | 0.9469 | 159.0 | 0.049 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 2 | 8 | coarse_far | 0.9598 | 114.5 | 0.043 | 0.447 | yes |  |
| high_depth_complexity | 1 | leaf | 2 | 16 | coarse_far | 0.9753 | 69.9 | 0.035 | 0.455 | yes |  |
| high_depth_complexity | 1 | leaf | 4 | 1 | coarse_near | 0.9469 | 159.0 | 0.055 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 4 | 2 | coarse_near | 0.9469 | 159.0 | 0.050 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 4 | 4 | symmetric | 0.9469 | 159.0 | 0.048 | 0.440 | yes |  |
| high_depth_complexity | 1 | leaf | 4 | 8 | coarse_far | 0.9598 | 114.5 | 0.041 | 0.447 | yes | yes |
| high_depth_complexity | 1 | leaf | 4 | 16 | coarse_far | 0.9753 | 69.9 | 0.034 | 0.455 | yes | yes |
| high_depth_complexity | 1 | leaf | 8 | 16 | coarse_far | 0.9929 | 50.5 | 0.031 | 0.448 | yes | yes |
| high_depth_complexity | 1 | leaf | 16 | 16 | symmetric | 1.0129 | 31.0 | 0.027 | 0.439 | yes | yes |
| high_depth_complexity | 1 | leaf | 16 | 32 | coarse_far | 1.2376 | 21.2 | 0.025 | 0.530 | yes | yes |
| high_depth_complexity | 1 | leaf | 32 | 16 | coarse_near | 1.2231 | 26.9 | 0.027 | 0.368 | yes | yes |
| high_depth_complexity | 1 | leaf | 32 | 32 | symmetric | 1.4478 | 17.1 | 0.024 | 0.457 | yes | yes |
| high_depth_complexity | 1 | depth | 4 | 4 | symmetric | 1.0861 | 28.6 | 0.028 | 0.481 | yes |  |
| high_depth_complexity | 1 | depth | 4 | 8 | coarse_near | 0.9734 | 111.4 | 0.043 | 0.431 | yes |  |
| high_depth_complexity | 1 | depth | 8 | 8 | symmetric | 0.9491 | 146.5 | 0.048 | 0.441 | yes |  |
| high_depth_complexity | 1 | depth | 8 | 16 | coarse_near | 0.9469 | 159.0 | 0.048 | 0.440 | yes |  |
| high_depth_complexity | 1 | depth | 8 | 48 | coarse_near | 0.9469 | 159.0 | 0.048 | 0.440 | yes |  |
| high_depth_complexity | 1 | depth | 16 | 8 | coarse_far | 0.9491 | 146.5 | 0.047 | 0.441 | yes |  |
| high_depth_complexity | 1 | depth | 16 | 16 | symmetric | 0.9469 | 159.0 | 0.048 | 0.440 | yes |  |
| high_depth_complexity | 1 | depth | 16 | 48 | coarse_near | 0.9469 | 159.0 | 0.048 | 0.440 | yes |  |
| high_depth_complexity | 1 | depth | 48 | 8 | coarse_far | 0.9491 | 146.5 | 0.046 | 0.441 | yes | yes |
| high_depth_complexity | 1 | depth | 48 | 16 | coarse_far | 0.9469 | 159.0 | 0.048 | 0.440 | yes |  |
| high_depth_complexity | 1 | depth | 48 | 48 | symmetric | 0.9469 | 159.0 | 0.047 | 0.440 | yes | yes |
| high_depth_complexity | 2 | leaf | 1 | 1 | symmetric | 0.9550 | 159.0 | 0.065 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 1 | 2 | coarse_far | 0.9550 | 159.0 | 0.054 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 1 | 4 | coarse_far | 0.9550 | 159.0 | 0.051 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 1 | 8 | coarse_far | 0.9678 | 114.2 | 0.044 | 0.445 | yes |  |
| high_depth_complexity | 2 | leaf | 1 | 16 | coarse_far | 0.9831 | 69.3 | 0.037 | 0.453 | yes |  |
| high_depth_complexity | 2 | leaf | 2 | 1 | coarse_near | 0.9550 | 159.0 | 0.056 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 2 | 2 | symmetric | 0.9550 | 159.0 | 0.050 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 2 | 4 | coarse_far | 0.9550 | 159.0 | 0.048 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 2 | 8 | coarse_far | 0.9678 | 114.2 | 0.042 | 0.445 | yes |  |
| high_depth_complexity | 2 | leaf | 2 | 16 | coarse_far | 0.9831 | 69.3 | 0.034 | 0.453 | yes |  |
| high_depth_complexity | 2 | leaf | 4 | 1 | coarse_near | 0.9550 | 159.0 | 0.054 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 4 | 2 | coarse_near | 0.9550 | 159.0 | 0.049 | 0.438 | yes |  |
| high_depth_complexity | 2 | leaf | 4 | 4 | symmetric | 0.9550 | 159.0 | 0.047 | 0.438 | yes |  |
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
| high_depth_complexity | 2 | depth | 8 | 8 | symmetric | 0.9576 | 146.2 | 0.046 | 0.440 | yes |  |
| high_depth_complexity | 2 | depth | 8 | 16 | coarse_near | 0.9550 | 159.0 | 0.048 | 0.438 | yes |  |
| high_depth_complexity | 2 | depth | 8 | 48 | coarse_near | 0.9550 | 159.0 | 0.047 | 0.438 | yes | yes |
| high_depth_complexity | 2 | depth | 16 | 8 | coarse_far | 0.9576 | 146.2 | 0.046 | 0.440 | yes |  |
| high_depth_complexity | 2 | depth | 16 | 16 | symmetric | 0.9550 | 159.0 | 0.047 | 0.438 | yes |  |
| high_depth_complexity | 2 | depth | 16 | 48 | coarse_near | 0.9550 | 159.0 | 0.047 | 0.438 | yes |  |
| high_depth_complexity | 2 | depth | 48 | 8 | coarse_far | 0.9576 | 146.2 | 0.046 | 0.440 | yes | yes |
| high_depth_complexity | 2 | depth | 48 | 16 | coarse_far | 0.9550 | 159.0 | 0.047 | 0.438 | yes |  |
| high_depth_complexity | 2 | depth | 48 | 48 | symmetric | 0.9550 | 159.0 | 0.047 | 0.438 | yes |  |
| high_depth_complexity | 3 | leaf | 1 | 1 | symmetric | 0.9738 | 159.0 | 0.065 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 1 | 2 | coarse_far | 0.9738 | 159.0 | 0.054 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 1 | 4 | coarse_far | 0.9738 | 159.0 | 0.051 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 1 | 8 | coarse_far | 0.9833 | 114.1 | 0.045 | 0.325 | yes |  |
| high_depth_complexity | 3 | leaf | 1 | 16 | coarse_far | 0.9949 | 69.2 | 0.037 | 0.333 | yes |  |
| high_depth_complexity | 3 | leaf | 2 | 1 | coarse_near | 0.9738 | 159.0 | 0.055 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 2 | 2 | symmetric | 0.9738 | 159.0 | 0.050 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 2 | 4 | coarse_far | 0.9738 | 159.0 | 0.048 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 2 | 8 | coarse_far | 0.9833 | 114.1 | 0.042 | 0.325 | yes |  |
| high_depth_complexity | 3 | leaf | 2 | 16 | coarse_far | 0.9949 | 69.2 | 0.034 | 0.333 | yes |  |
| high_depth_complexity | 3 | leaf | 4 | 1 | coarse_near | 0.9738 | 159.0 | 0.054 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 4 | 2 | coarse_near | 0.9738 | 159.0 | 0.049 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 4 | 4 | symmetric | 0.9738 | 159.0 | 0.047 | 0.319 | yes |  |
| high_depth_complexity | 3 | leaf | 4 | 8 | coarse_far | 0.9833 | 114.1 | 0.041 | 0.325 | yes | yes |
| high_depth_complexity | 3 | leaf | 4 | 16 | coarse_far | 0.9949 | 69.2 | 0.033 | 0.333 | yes | yes |
| high_depth_complexity | 3 | leaf | 8 | 8 | symmetric | 0.9935 | 95.0 | 0.038 | 0.322 | yes | yes |
| high_depth_complexity | 3 | leaf | 8 | 16 | coarse_far | 1.0051 | 50.1 | 0.031 | 0.330 | yes | yes |
| high_depth_complexity | 3 | leaf | 16 | 16 | symmetric | 1.0166 | 31.0 | 0.027 | 0.326 | yes | yes |
| high_depth_complexity | 3 | leaf | 16 | 32 | coarse_far | 1.1868 | 20.6 | 0.024 | 0.419 | yes | yes |
| high_depth_complexity | 3 | leaf | 32 | 16 | coarse_near | 1.1214 | 26.9 | 0.026 | 0.300 | yes | yes |
| high_depth_complexity | 3 | leaf | 32 | 32 | symmetric | 1.2917 | 16.5 | 0.023 | 0.389 | yes | yes |
| high_depth_complexity | 3 | depth | 4 | 4 | symmetric | 1.0976 | 27.6 | 0.026 | 0.371 | yes | yes |
| high_depth_complexity | 3 | depth | 8 | 8 | symmetric | 0.9761 | 145.4 | 0.046 | 0.320 | yes |  |
| high_depth_complexity | 3 | depth | 8 | 16 | coarse_near | 0.9739 | 158.7 | 0.047 | 0.319 | yes |  |
| high_depth_complexity | 3 | depth | 8 | 48 | coarse_near | 0.9739 | 158.7 | 0.047 | 0.319 | yes |  |
| high_depth_complexity | 3 | depth | 16 | 8 | coarse_far | 0.9760 | 145.8 | 0.045 | 0.320 | yes | yes |
| high_depth_complexity | 3 | depth | 16 | 16 | symmetric | 0.9738 | 159.0 | 0.047 | 0.319 | yes |  |
| high_depth_complexity | 3 | depth | 16 | 48 | coarse_near | 0.9738 | 159.0 | 0.047 | 0.319 | yes |  |
| high_depth_complexity | 3 | depth | 48 | 8 | coarse_far | 0.9760 | 145.8 | 0.045 | 0.320 | yes |  |
| high_depth_complexity | 3 | depth | 48 | 16 | coarse_far | 0.9738 | 159.0 | 0.047 | 0.319 | yes | yes |
| high_depth_complexity | 3 | depth | 48 | 48 | symmetric | 0.9738 | 159.0 | 0.047 | 0.319 | yes |  |
| high_depth_complexity | 4 | leaf | 1 | 1 | symmetric | 0.9897 | 159.0 | 0.063 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 1 | 2 | coarse_far | 0.9897 | 159.0 | 0.052 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 1 | 4 | coarse_far | 0.9897 | 159.0 | 0.050 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 1 | 8 | coarse_far | 0.9942 | 112.8 | 0.043 | 0.153 | yes |  |
| high_depth_complexity | 4 | leaf | 1 | 16 | coarse_far | 0.9996 | 66.6 | 0.036 | 0.157 | yes |  |
| high_depth_complexity | 4 | leaf | 2 | 1 | coarse_near | 0.9897 | 159.0 | 0.054 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 2 | 2 | symmetric | 0.9897 | 159.0 | 0.049 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 2 | 4 | coarse_far | 0.9897 | 159.0 | 0.047 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 2 | 8 | coarse_far | 0.9942 | 112.8 | 0.041 | 0.153 | yes |  |
| high_depth_complexity | 4 | leaf | 2 | 16 | coarse_far | 0.9996 | 66.6 | 0.033 | 0.157 | yes |  |
| high_depth_complexity | 4 | leaf | 4 | 1 | coarse_near | 0.9897 | 159.0 | 0.054 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 4 | 2 | coarse_near | 0.9897 | 159.0 | 0.048 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 4 | 4 | symmetric | 0.9897 | 159.0 | 0.046 | 0.149 | yes |  |
| high_depth_complexity | 4 | leaf | 4 | 8 | coarse_far | 0.9942 | 112.8 | 0.040 | 0.153 | yes | yes |
| high_depth_complexity | 4 | leaf | 4 | 16 | coarse_far | 0.9996 | 66.6 | 0.032 | 0.157 | yes | yes |
| high_depth_complexity | 4 | leaf | 8 | 1 | coarse_near | 0.9941 | 141.2 | 0.052 | 0.148 | yes |  |
| high_depth_complexity | 4 | leaf | 8 | 2 | coarse_near | 0.9941 | 141.2 | 0.046 | 0.148 | yes |  |
| high_depth_complexity | 4 | leaf | 8 | 4 | coarse_near | 0.9941 | 141.2 | 0.044 | 0.148 | yes | yes |
| high_depth_complexity | 4 | leaf | 8 | 8 | symmetric | 0.9986 | 95.0 | 0.037 | 0.152 | yes | yes |
| high_depth_complexity | 4 | leaf | 8 | 16 | coarse_far | 1.0040 | 48.8 | 0.030 | 0.156 | yes | yes |
| high_depth_complexity | 4 | leaf | 16 | 16 | symmetric | 1.0090 | 31.0 | 0.027 | 0.156 | yes | yes |
| high_depth_complexity | 4 | leaf | 16 | 32 | coarse_far | 1.0896 | 20.2 | 0.024 | 0.217 | yes | yes |
| high_depth_complexity | 4 | leaf | 32 | 16 | coarse_near | 1.0520 | 27.2 | 0.025 | 0.150 | yes | yes |
| high_depth_complexity | 4 | leaf | 32 | 32 | symmetric | 1.1326 | 16.4 | 0.022 | 0.210 | yes | yes |
| high_depth_complexity | 4 | depth | 4 | 4 | symmetric | 1.0492 | 27.3 | 0.025 | 0.189 | yes | yes |
| high_depth_complexity | 4 | depth | 4 | 8 | coarse_near | 0.9968 | 112.6 | 0.040 | 0.149 | yes | yes |
| high_depth_complexity | 4 | depth | 8 | 8 | symmetric | 0.9908 | 144.8 | 0.045 | 0.150 | yes |  |
| high_depth_complexity | 4 | depth | 8 | 16 | coarse_near | 0.9897 | 159.0 | 0.047 | 0.149 | yes |  |
| high_depth_complexity | 4 | depth | 8 | 48 | coarse_near | 0.9897 | 159.0 | 0.046 | 0.149 | yes |  |
| high_depth_complexity | 4 | depth | 16 | 8 | coarse_far | 0.9908 | 144.8 | 0.046 | 0.150 | yes |  |
| high_depth_complexity | 4 | depth | 16 | 16 | symmetric | 0.9897 | 159.0 | 0.046 | 0.149 | yes |  |
| high_depth_complexity | 4 | depth | 16 | 48 | coarse_near | 0.9897 | 159.0 | 0.046 | 0.149 | yes |  |
| high_depth_complexity | 4 | depth | 48 | 8 | coarse_far | 0.9908 | 144.8 | 0.045 | 0.150 | yes | yes |
| high_depth_complexity | 4 | depth | 48 | 16 | coarse_far | 0.9897 | 159.0 | 0.046 | 0.149 | yes |  |
| high_depth_complexity | 4 | depth | 48 | 48 | symmetric | 0.9897 | 159.0 | 0.046 | 0.149 | yes | yes |
| high_depth_complexity | 5 | leaf | 1 | 1 | symmetric | 0.9962 | 159.0 | 0.064 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 1 | 2 | coarse_far | 0.9962 | 159.0 | 0.053 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 1 | 4 | coarse_far | 0.9962 | 159.0 | 0.050 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 1 | 8 | coarse_far | 0.9976 | 113.3 | 0.044 | 0.050 | yes |  |
| high_depth_complexity | 5 | leaf | 1 | 16 | coarse_far | 0.9996 | 67.6 | 0.036 | 0.052 | yes |  |
| high_depth_complexity | 5 | leaf | 2 | 1 | coarse_near | 0.9962 | 159.0 | 0.055 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 2 | 2 | symmetric | 0.9962 | 159.0 | 0.050 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 2 | 4 | coarse_far | 0.9962 | 159.0 | 0.048 | 0.049 | yes | yes |
| high_depth_complexity | 5 | leaf | 2 | 8 | coarse_far | 0.9976 | 113.3 | 0.042 | 0.050 | yes | yes |
| high_depth_complexity | 5 | leaf | 2 | 16 | coarse_far | 0.9996 | 67.6 | 0.033 | 0.052 | yes | yes |
| high_depth_complexity | 5 | leaf | 4 | 1 | coarse_near | 0.9962 | 159.0 | 0.054 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 4 | 2 | coarse_near | 0.9962 | 159.0 | 0.049 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 4 | 4 | symmetric | 0.9962 | 159.0 | 0.047 | 0.049 | yes |  |
| high_depth_complexity | 5 | leaf | 4 | 8 | coarse_far | 0.9976 | 113.2 | 0.040 | 0.050 | yes | yes |
| high_depth_complexity | 5 | leaf | 4 | 16 | coarse_far | 0.9996 | 67.5 | 0.032 | 0.052 | yes | yes |
| high_depth_complexity | 5 | leaf | 8 | 8 | symmetric | 0.9992 | 95.0 | 0.038 | 0.050 | yes | yes |
| high_depth_complexity | 5 | leaf | 8 | 16 | coarse_far | 1.0011 | 49.3 | 0.030 | 0.052 | yes | yes |
| high_depth_complexity | 5 | leaf | 16 | 16 | symmetric | 1.0028 | 31.0 | 0.027 | 0.052 | yes | yes |
| high_depth_complexity | 5 | leaf | 16 | 32 | coarse_far | 1.0264 | 20.8 | 0.024 | 0.073 | yes | yes |
| high_depth_complexity | 5 | leaf | 32 | 16 | coarse_near | 1.0137 | 27.6 | 0.026 | 0.051 | yes | yes |
| high_depth_complexity | 5 | leaf | 32 | 32 | symmetric | 1.0373 | 17.3 | 0.023 | 0.072 | yes | yes |
| high_depth_complexity | 5 | depth | 4 | 4 | symmetric | 1.0176 | 27.4 | 0.026 | 0.065 | yes | yes |
| high_depth_complexity | 5 | depth | 8 | 8 | symmetric | 0.9965 | 141.7 | 0.045 | 0.049 | yes |  |
| high_depth_complexity | 5 | depth | 8 | 16 | coarse_near | 0.9962 | 157.2 | 0.047 | 0.049 | yes |  |
| high_depth_complexity | 5 | depth | 8 | 48 | coarse_near | 0.9962 | 157.2 | 0.047 | 0.049 | yes | yes |
| high_depth_complexity | 5 | depth | 16 | 8 | coarse_far | 0.9965 | 143.5 | 0.045 | 0.049 | yes |  |
| high_depth_complexity | 5 | depth | 16 | 16 | symmetric | 0.9962 | 159.0 | 0.047 | 0.049 | yes |  |
| high_depth_complexity | 5 | depth | 16 | 48 | coarse_near | 0.9962 | 159.0 | 0.047 | 0.049 | yes |  |
| high_depth_complexity | 5 | depth | 48 | 8 | coarse_far | 0.9965 | 143.5 | 0.045 | 0.049 | yes | yes |
| high_depth_complexity | 5 | depth | 48 | 16 | coarse_far | 0.9962 | 159.0 | 0.047 | 0.049 | yes | yes |
| high_depth_complexity | 5 | depth | 48 | 48 | symmetric | 0.9962 | 159.0 | 0.047 | 0.049 | yes |  |

Only Pareto-front rows are listed (full table: pareto.csv).

**Pareto gate:** PASS: a coarse-far setting stays within 1 % of the symmetric default C/C_SAH with >= 20 % fewer nodes or less build time on >= 2 shells for the bunny and a contrast mesh (bunny 2/6 shells; elongated_diagonal 2/6 shells; high_depth_complexity 3/6 shells).

## 4. Not covered

- Other root families: unavailable (the sweep builds only the labeller's axis-aligned view-optimal root); never substituted.
- occlusion-camera-motion-cost (camera-path near/far flip cost): not built.
