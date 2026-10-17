# Depth-budget headroom audit (`.nospdp`, Model 3)

Question: **is choosing the split depth PER VIEW worth anything over fixing one depth for every view?**

- views: 6000 (6000 usable)
- gate: gain >= 1.0 % over the best fixed depth on >= 2 shells, for some lambda
- best fixed depth (pooled): D = 3 (mean C/C_SAH 0.97363)
- **verdict: NOTHING TO LEARN: the best lambda (0.00200) clears 1.0 % over the best fixed depth on only 0 shell(s) (need 2); pooled gain 0.318 %. The depth head is not worth training on this dataset.**

## Pooled

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.97363 | 0.98770 | 0.97321 | **0.042** | 0.98570 | 6000 | fail |
| 0.00050 | 3 | 0.97363 | 0.98770 | 0.97625 | **0.089** | 0.98573 | 6000 | fail |
| 0.00100 | 3 | 0.97363 | 0.98770 | 0.97895 | **0.169** | 0.98525 | 6000 | fail |
| 0.00200 | 2 | 0.98035 | 0.98770 | 0.98317 | **0.318** | 0.98563 | 6000 | fail |
| 0.00500 | 1 | 0.98770 | 0.98770 | 0.98958 | **0.311** | 0.98547 | 6000 | fail |

## Per distance shell


### shell 0 (mean radius 0.1499, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.95408 | 0.97806 | 0.95366 | **0.043** | 0.97419 | 1000 | fail |
| 0.00050 | 3 | 0.95408 | 0.97806 | 0.95683 | **0.075** | 0.97535 | 1000 | fail |
| 0.00100 | 3 | 0.95408 | 0.97806 | 0.95979 | **0.129** | 0.97506 | 1000 | fail |
| 0.00200 | 3 | 0.95408 | 0.97806 | 0.96505 | **0.304** | 0.97433 | 1000 | fail |
| 0.00500 | 2 | 0.96464 | 0.97806 | 0.97530 | **0.434** | 0.97344 | 1000 | fail |

### shell 1 (mean radius 0.2248, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.97585 | 0.99171 | 0.97552 | **0.033** | 0.98768 | 1000 | fail |
| 0.00050 | 3 | 0.97585 | 0.99171 | 0.97869 | **0.066** | 0.98857 | 1000 | fail |
| 0.00100 | 3 | 0.97585 | 0.99171 | 0.98162 | **0.123** | 0.98804 | 1000 | fail |
| 0.00200 | 2 | 0.98340 | 0.99171 | 0.98645 | **0.294** | 0.98784 | 1000 | fail |
| 0.00500 | 1 | 0.99171 | 0.99171 | 0.99279 | **0.392** | 0.98756 | 1000 | fail |

### shell 2 (mean radius 0.3747, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.98076 | 0.99321 | 0.98030 | **0.046** | 0.99025 | 1000 | fail |
| 0.00050 | 3 | 0.98076 | 0.99321 | 0.98330 | **0.096** | 0.99081 | 1000 | fail |
| 0.00100 | 3 | 0.98076 | 0.99321 | 0.98595 | **0.181** | 0.99032 | 1000 | fail |
| 0.00200 | 2 | 0.98686 | 0.99321 | 0.99003 | **0.283** | 0.99022 | 1000 | fail |
| 0.00500 | 1 | 0.99321 | 0.99321 | 0.99556 | **0.265** | 0.99024 | 1000 | fail |

### shell 3 (mean radius 0.7494, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.97624 | 0.98968 | 0.97563 | **0.060** | 0.98689 | 1000 | fail |
| 0.00050 | 3 | 0.97624 | 0.98968 | 0.97860 | **0.114** | 0.98796 | 1000 | fail |
| 0.00100 | 3 | 0.97624 | 0.98968 | 0.98130 | **0.193** | 0.98735 | 1000 | fail |
| 0.00200 | 2 | 0.98310 | 0.98968 | 0.98561 | **0.349** | 0.98761 | 1000 | fail |
| 0.00500 | 1 | 0.98968 | 0.98968 | 0.99222 | **0.246** | 0.98693 | 1000 | fail |

### shell 4 (mean radius 1.4988, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.97299 | 0.98431 | 0.97248 | **0.052** | 0.98431 | 1000 | fail |
| 0.00050 | 3 | 0.97299 | 0.98431 | 0.97543 | **0.107** | 0.98451 | 1000 | fail |
| 0.00100 | 3 | 0.97299 | 0.98431 | 0.97804 | **0.195** | 0.98412 | 1000 | fail |
| 0.00200 | 2 | 0.97864 | 0.98431 | 0.98205 | **0.259** | 0.98440 | 1000 | fail |
| 0.00500 | 1 | 0.98431 | 0.98431 | 0.98790 | **0.142** | 0.98357 | 1000 | fail |

### shell 5 (mean radius 2.9976, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.98188 | 0.98920 | 0.98169 | **0.020** | 0.98934 | 1000 | fail |
| 0.00050 | 3 | 0.98188 | 0.98920 | 0.98465 | **0.074** | 0.98966 | 1000 | fail |
| 0.00100 | 2 | 0.98545 | 0.98920 | 0.98698 | **0.147** | 0.98915 | 1000 | fail |
| 0.00200 | 1 | 0.98920 | 0.98920 | 0.98983 | **0.137** | 0.98931 | 1000 | fail |
| 0.00500 | 1 | 0.98920 | 0.98920 | 0.99373 | **0.047** | 0.98902 | 1000 | fail |

## Not reported, and why

Plan section 1.2 row (d), "best fixed depth with the best constant planes", needs the cost of a tree built from ONE pose-independent (axis, t) set. That number cannot be derived from the stored cost vectors -- it requires rebuilding the tree per view with the constant planes and re-tracing that view's rays -- so this audit does not print a number for it rather than estimating one.
