# Depth-budget headroom audit (`.nospdp`, Model 3)

Question: **is choosing the split depth PER VIEW worth anything over fixing one depth for every view?**

- views: 24 (24 usable)
- gate: gain >= 1.0 % over the best fixed depth on >= 2 shells, for some lambda
- best fixed depth (pooled): D = 1 (mean C/C_SAH 0.96036)
- **verdict: NOTHING TO LEARN: the best lambda (0.00000) clears 1.0 % over the best fixed depth on only 0 shell(s) (need 2); pooled gain 0.240 %. The depth head is not worth training on this dataset.**

## Pooled

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.96036 | 0.96036 | 0.95797 | **0.240** | 0.99509 | 24 | fail |
| 0.00050 | 1 | 0.96036 | 0.96036 | 0.95861 | **0.175** | 0.99772 | 24 | fail |
| 0.00100 | 1 | 0.96036 | 0.96036 | 0.95925 | **0.111** | 0.98861 | 24 | fail |
| 0.00200 | 1 | 0.96036 | 0.96036 | 0.96046 | **-0.010** | 0.99587 | 24 | fail |
| 0.00500 | 1 | 0.96036 | 0.96036 | 0.96386 | **-0.350** | 0.99884 | 24 | fail |

## Per distance shell


### shell 0 (mean radius 0.2248, 8 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.97758 | 0.97758 | 0.97474 | **0.284** | 1.00317 | 8 | fail |
| 0.00050 | 1 | 0.97758 | 0.97758 | 0.97549 | **0.209** | 1.00269 | 8 | fail |
| 0.00100 | 1 | 0.97758 | 0.97758 | 0.97622 | **0.135** | 0.98888 | 8 | fail |
| 0.00200 | 1 | 0.97758 | 0.97758 | 0.97746 | **0.012** | 0.99580 | 8 | fail |
| 0.00500 | 1 | 0.97758 | 0.97758 | 0.98069 | **-0.312** | 1.00636 | 8 | fail |

### shell 1 (mean radius 0.3747, 8 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.96641 | 0.96641 | 0.96206 | **0.435** | 1.00920 | 8 | fail |
| 0.00050 | 1 | 0.96641 | 0.96641 | 0.96275 | **0.366** | 1.01578 | 8 | fail |
| 0.00100 | 1 | 0.96641 | 0.96641 | 0.96344 | **0.297** | 0.99617 | 8 | fail |
| 0.00200 | 1 | 0.96641 | 0.96641 | 0.96481 | **0.160** | 1.02008 | 8 | fail |
| 0.00500 | 1 | 0.96641 | 0.96641 | 0.96878 | **-0.237** | 1.02025 | 8 | fail |

### shell 2 (mean radius 0.7494, 8 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.93710 | 0.93710 | 0.93710 | **0.000** | 0.97896 | 8 | fail |
| 0.00050 | 1 | 0.93710 | 0.93710 | 0.93760 | **-0.050** | 0.99217 | 8 | fail |
| 0.00100 | 1 | 0.93710 | 0.93710 | 0.93810 | **-0.100** | 0.97977 | 8 | fail |
| 0.00200 | 1 | 0.93710 | 0.93710 | 0.93910 | **-0.200** | 0.98583 | 8 | fail |
| 0.00500 | 1 | 0.93710 | 0.93710 | 0.94210 | **-0.500** | 1.00406 | 8 | fail |

## Not reported, and why

Plan section 1.2 row (d), "best fixed depth with the best constant planes", needs the cost of a tree built from ONE pose-independent (axis, t) set. That number cannot be derived from the stored cost vectors -- it requires rebuilding the tree per view with the constant planes and re-tracing that view's rays -- so this audit does not print a number for it rather than estimating one.
