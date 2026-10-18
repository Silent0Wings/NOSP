# Depth-budget headroom audit (`.nospdp`, Model 3)

Question: **is choosing the split depth PER VIEW worth anything over fixing one depth for every view?**

- views: 6000 (6000 usable)
- gate: gain >= 1.0 % over the best fixed depth on >= 2 shells, for some lambda
- best fixed depth (pooled): D = 1 (mean C/C_SAH 0.96651)
- **verdict: NOTHING TO LEARN: the best lambda (0.00000) clears 1.0 % over the best fixed depth on only 0 shell(s) (need 2); pooled gain 0.430 %. The depth head is not worth training on this dataset.**

## Pooled

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.96651 | 0.96651 | 0.96221 | **0.430** | 0.97851 | 6000 | fail |
| 0.00050 | 1 | 0.96651 | 0.96651 | 0.96312 | **0.390** | 0.97852 | 6000 | fail |
| 0.00100 | 1 | 0.96651 | 0.96651 | 0.96395 | **0.356** | 0.97857 | 6000 | fail |
| 0.00200 | 1 | 0.96651 | 0.96651 | 0.96542 | **0.310** | 0.97778 | 6000 | fail |
| 0.00500 | 1 | 0.96651 | 0.96651 | 0.96855 | **0.296** | 0.97756 | 6000 | fail |

## Per distance shell


### shell 0 (mean radius 0.6239, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.91350 | 0.93774 | 0.91350 | **0.000** | 0.94383 | 1000 | fail |
| 0.00050 | 3 | 0.91350 | 0.93774 | 0.91657 | **0.043** | 0.94745 | 1000 | fail |
| 0.00100 | 3 | 0.91350 | 0.93774 | 0.91951 | **0.098** | 0.94545 | 1000 | fail |
| 0.00200 | 3 | 0.91350 | 0.93774 | 0.92465 | **0.285** | 0.94363 | 1000 | fail |
| 0.00500 | 2 | 0.92318 | 0.93774 | 0.93503 | **0.315** | 0.94275 | 1000 | fail |

### shell 1 (mean radius 0.9359, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.94678 | 0.94678 | 0.94576 | **0.102** | 0.96595 | 1000 | fail |
| 0.00050 | 1 | 0.94678 | 0.94678 | 0.94649 | **0.079** | 0.96743 | 1000 | fail |
| 0.00100 | 1 | 0.94678 | 0.94678 | 0.94712 | **0.066** | 0.96756 | 1000 | fail |
| 0.00200 | 1 | 0.94678 | 0.94678 | 0.94820 | **0.058** | 0.96448 | 1000 | fail |
| 0.00500 | 1 | 0.94678 | 0.94678 | 0.95047 | **0.131** | 0.96494 | 1000 | fail |

### shell 2 (mean radius 1.5598, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.95487 | 0.95487 | 0.95482 | **0.006** | 0.97445 | 1000 | fail |
| 0.00050 | 1 | 0.95487 | 0.95487 | 0.95512 | **0.025** | 0.97583 | 1000 | fail |
| 0.00100 | 1 | 0.95487 | 0.95487 | 0.95542 | **0.045** | 0.97638 | 1000 | fail |
| 0.00200 | 1 | 0.95487 | 0.95487 | 0.95600 | **0.087** | 0.97448 | 1000 | fail |
| 0.00500 | 1 | 0.95487 | 0.95487 | 0.95760 | **0.227** | 0.97465 | 1000 | fail |

### shell 3 (mean radius 3.1195, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.97387 | 0.97387 | 0.97379 | **0.008** | 0.98850 | 1000 | fail |
| 0.00050 | 1 | 0.97387 | 0.97387 | 0.97418 | **0.019** | 0.98911 | 1000 | fail |
| 0.00100 | 1 | 0.97387 | 0.97387 | 0.97454 | **0.033** | 0.98914 | 1000 | fail |
| 0.00200 | 1 | 0.97387 | 0.97387 | 0.97519 | **0.068** | 0.98811 | 1000 | fail |
| 0.00500 | 1 | 0.97387 | 0.97387 | 0.97694 | **0.194** | 0.98851 | 1000 | fail |

### shell 4 (mean radius 6.2390, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.98978 | 0.98978 | 0.98967 | **0.011** | 0.99625 | 1000 | fail |
| 0.00050 | 1 | 0.98978 | 0.98978 | 0.99003 | **0.026** | 0.99645 | 1000 | fail |
| 0.00100 | 1 | 0.98978 | 0.98978 | 0.99035 | **0.043** | 0.99641 | 1000 | fail |
| 0.00200 | 1 | 0.98978 | 0.98978 | 0.99095 | **0.084** | 0.99625 | 1000 | fail |
| 0.00500 | 1 | 0.98978 | 0.98978 | 0.99243 | **0.235** | 0.99642 | 1000 | fail |

### shell 5 (mean radius 12.4781, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.99603 | 0.99603 | 0.99572 | **0.031** | 0.99831 | 1000 | fail |
| 0.00050 | 1 | 0.99603 | 0.99603 | 0.99632 | **0.021** | 0.99845 | 1000 | fail |
| 0.00100 | 1 | 0.99603 | 0.99603 | 0.99679 | **0.023** | 0.99819 | 1000 | fail |
| 0.00200 | 1 | 0.99603 | 0.99603 | 0.99750 | **0.053** | 0.99835 | 1000 | fail |
| 0.00500 | 0 | 1.00000 | 0.99603 | 0.99882 | **0.118** | 0.99830 | 1000 | fail |

## Not reported, and why

Plan section 1.2 row (d), "best fixed depth with the best constant planes", needs the cost of a tree built from ONE pose-independent (axis, t) set. That number cannot be derived from the stored cost vectors -- it requires rebuilding the tree per view with the constant planes and re-tracing that view's rays -- so this audit does not print a number for it rather than estimating one.
