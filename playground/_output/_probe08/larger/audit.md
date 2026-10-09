# Depth-budget headroom audit (`.nospdp`, Model 3)

Question: **is choosing the split depth PER VIEW worth anything over fixing one depth for every view?**

- views: 384 (384 usable)
- gate: gain >= 1.0 % over the best fixed depth on >= 2 shells, for some lambda
- best fixed depth (pooled): D = 1 (mean C/C_SAH 0.97770)
- **verdict: NOTHING TO LEARN: the best lambda (0.00000) clears 1.0 % over the best fixed depth on only 0 shell(s) (need 2); pooled gain 0.063 %. The depth head is not worth training on this dataset.**

## Pooled

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.97770 | 0.97770 | 0.97706 | **0.063** | 1.00222 | 384 | fail |
| 0.00050 | 1 | 0.97770 | 0.97770 | 0.97759 | **0.011** | 1.00141 | 384 | fail |
| 0.00100 | 1 | 0.97770 | 0.97770 | 0.97809 | **-0.039** | 0.99902 | 384 | fail |
| 0.00200 | 1 | 0.97770 | 0.97770 | 0.97906 | **-0.136** | 1.00003 | 384 | fail |
| 0.00500 | 1 | 0.97770 | 0.97770 | 0.98175 | **-0.405** | 1.00337 | 384 | fail |

## Per distance shell


### shell 0 (mean radius 0.1499, 64 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.97753 | 0.97753 | 0.97654 | **0.099** | 1.00817 | 64 | fail |
| 0.00050 | 1 | 0.97753 | 0.97753 | 0.97712 | **0.041** | 1.00735 | 64 | fail |
| 0.00100 | 1 | 0.97753 | 0.97753 | 0.97766 | **-0.013** | 0.99684 | 64 | fail |
| 0.00200 | 1 | 0.97753 | 0.97753 | 0.97871 | **-0.118** | 0.99764 | 64 | fail |
| 0.00500 | 1 | 0.97753 | 0.97753 | 0.98163 | **-0.410** | 1.00437 | 64 | fail |

### shell 1 (mean radius 0.2248, 64 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.98947 | 0.98947 | 0.98840 | **0.107** | 1.01361 | 64 | fail |
| 0.00050 | 1 | 0.98947 | 0.98947 | 0.98890 | **0.057** | 1.01252 | 64 | fail |
| 0.00100 | 1 | 0.98947 | 0.98947 | 0.98939 | **0.009** | 1.00575 | 64 | fail |
| 0.00200 | 1 | 0.98947 | 0.98947 | 0.99029 | **-0.082** | 1.00641 | 64 | fail |
| 0.00500 | 1 | 0.98947 | 0.98947 | 0.99259 | **-0.311** | 1.01152 | 64 | fail |

### shell 2 (mean radius 0.3747, 64 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.98740 | 0.98740 | 0.98644 | **0.096** | 1.01381 | 64 | fail |
| 0.00050 | 1 | 0.98740 | 0.98740 | 0.98687 | **0.053** | 1.01277 | 64 | fail |
| 0.00100 | 1 | 0.98740 | 0.98740 | 0.98730 | **0.010** | 1.00819 | 64 | fail |
| 0.00200 | 1 | 0.98740 | 0.98740 | 0.98815 | **-0.076** | 1.01164 | 64 | fail |
| 0.00500 | 1 | 0.98740 | 0.98740 | 0.99059 | **-0.319** | 1.01514 | 64 | fail |

### shell 3 (mean radius 0.7494, 64 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.96741 | 0.96741 | 0.96696 | **0.045** | 1.00304 | 64 | fail |
| 0.00050 | 1 | 0.96741 | 0.96741 | 0.96749 | **-0.008** | 0.99968 | 64 | fail |
| 0.00100 | 1 | 0.96741 | 0.96741 | 0.96798 | **-0.057** | 0.99198 | 64 | fail |
| 0.00200 | 1 | 0.96741 | 0.96741 | 0.96895 | **-0.154** | 0.99420 | 64 | fail |
| 0.00500 | 1 | 0.96741 | 0.96741 | 0.97174 | **-0.433** | 0.99878 | 64 | fail |

### shell 4 (mean radius 1.4988, 64 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.96735 | 0.96735 | 0.96725 | **0.011** | 0.99729 | 64 | fail |
| 0.00050 | 1 | 0.96735 | 0.96735 | 0.96775 | **-0.040** | 0.99788 | 64 | fail |
| 0.00100 | 1 | 0.96735 | 0.96735 | 0.96825 | **-0.089** | 0.99327 | 64 | fail |
| 0.00200 | 1 | 0.96735 | 0.96735 | 0.96922 | **-0.186** | 0.99426 | 64 | fail |
| 0.00500 | 1 | 0.96735 | 0.96735 | 0.97205 | **-0.469** | 0.99932 | 64 | fail |

### shell 5 (mean radius 2.9976, 64 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.97703 | 0.97703 | 0.97680 | **0.023** | 0.99245 | 64 | fail |
| 0.00050 | 1 | 0.97703 | 0.97703 | 0.97739 | **-0.035** | 0.99361 | 64 | fail |
| 0.00100 | 1 | 0.97703 | 0.97703 | 0.97795 | **-0.092** | 0.99174 | 64 | fail |
| 0.00200 | 1 | 0.97703 | 0.97703 | 0.97901 | **-0.198** | 0.99146 | 64 | fail |
| 0.00500 | 1 | 0.97703 | 0.97703 | 0.98193 | **-0.490** | 0.99544 | 64 | fail |

## Not reported, and why

Plan section 1.2 row (d), "best fixed depth with the best constant planes", needs the cost of a tree built from ONE pose-independent (axis, t) set. That number cannot be derived from the stored cost vectors -- it requires rebuilding the tree per view with the constant planes and re-tracing that view's rays -- so this audit does not print a number for it rather than estimating one.
