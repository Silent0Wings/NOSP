# Depth-budget headroom audit (`.nospdp`, Model 3)

Question: **is choosing the split depth PER VIEW worth anything over fixing one depth for every view?**

- views: 48 (48 usable)
- gate: gain >= 1.0 % over the best fixed depth on >= 2 shells, for some lambda
- best fixed depth (pooled): D = 3 (mean C/C_SAH 0.93602)
- **verdict: NOTHING TO LEARN: the best lambda (0.00500) clears 1.0 % over the best fixed depth on only 0 shell(s) (need 2); pooled gain 0.658 %. The depth head is not worth training on this dataset.**

## Pooled

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.93602 | 0.96252 | 0.93560 | **0.042** | 0.96278 | 48 | fail |
| 0.00050 | 3 | 0.93602 | 0.96252 | 0.93835 | **0.116** | 0.96152 | 48 | fail |
| 0.00100 | 3 | 0.93602 | 0.96252 | 0.94102 | **0.199** | 0.96758 | 48 | fail |
| 0.00200 | 3 | 0.93602 | 0.96252 | 0.94576 | **0.425** | 0.96421 | 48 | fail |
| 0.00500 | 2 | 0.94757 | 0.96252 | 0.95599 | **0.658** | 0.96056 | 48 | fail |

## Per distance shell


### shell 0 (mean radius 0.1499, 8 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.94423 | 0.97067 | 0.94391 | **0.031** | 0.96329 | 8 | fail |
| 0.00050 | 3 | 0.94423 | 0.97067 | 0.94712 | **0.061** | 0.96491 | 8 | fail |
| 0.00100 | 3 | 0.94423 | 0.97067 | 0.95005 | **0.118** | 0.97622 | 8 | fail |
| 0.00200 | 3 | 0.94423 | 0.97067 | 0.95495 | **0.327** | 0.95742 | 8 | fail |
| 0.00500 | 2 | 0.95588 | 0.97067 | 0.96626 | **0.462** | 0.95354 | 8 | fail |

### shell 1 (mean radius 0.2248, 8 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.95332 | 0.97758 | 0.95332 | **0.000** | 0.98014 | 8 | fail |
| 0.00050 | 3 | 0.95332 | 0.97758 | 0.95682 | **0.000** | 0.96854 | 8 | fail |
| 0.00100 | 3 | 0.95332 | 0.97758 | 0.96011 | **0.021** | 0.98333 | 8 | fail |
| 0.00200 | 3 | 0.95332 | 0.97758 | 0.96520 | **0.212** | 0.96557 | 8 | fail |
| 0.00500 | 2 | 0.96582 | 0.97758 | 0.97518 | **0.564** | 0.97442 | 8 | fail |

### shell 2 (mean radius 0.3747, 8 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.93923 | 0.96641 | 0.93923 | **0.000** | 0.96851 | 8 | fail |
| 0.00050 | 3 | 0.93923 | 0.96641 | 0.94273 | **0.000** | 0.95713 | 8 | fail |
| 0.00100 | 3 | 0.93923 | 0.96641 | 0.94623 | **0.000** | 0.98186 | 8 | fail |
| 0.00200 | 3 | 0.93923 | 0.96641 | 0.95302 | **0.021** | 0.95518 | 8 | fail |
| 0.00500 | 2 | 0.95426 | 0.96641 | 0.96386 | **0.540** | 0.95880 | 8 | fail |

### shell 3 (mean radius 0.7494, 8 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.88852 | 0.93710 | 0.88798 | **0.054** | 0.92517 | 8 | fail |
| 0.00050 | 3 | 0.88852 | 0.93710 | 0.89123 | **0.079** | 0.91902 | 8 | fail |
| 0.00100 | 3 | 0.88852 | 0.93710 | 0.89448 | **0.104** | 0.95339 | 8 | fail |
| 0.00200 | 3 | 0.88852 | 0.93710 | 0.90077 | **0.176** | 0.91607 | 8 | fail |
| 0.00500 | 3 | 0.88852 | 0.93710 | 0.91650 | **0.702** | 0.92324 | 8 | fail |

### shell 4 (mean radius 1.4988, 8 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.89733 | 0.92805 | 0.89568 | **0.165** | 0.92164 | 8 | fail |
| 0.00050 | 3 | 0.89733 | 0.92805 | 0.89843 | **0.240** | 0.91935 | 8 | fail |
| 0.00100 | 3 | 0.89733 | 0.92805 | 0.90118 | **0.315** | 0.95061 | 8 | fail |
| 0.00200 | 3 | 0.89733 | 0.92805 | 0.90594 | **0.539** | 0.92387 | 8 | fail |
| 0.00500 | 2 | 0.90614 | 0.92805 | 0.91756 | **0.358** | 0.93488 | 8 | fail |

### shell 5 (mean radius 2.9976, 8 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 2 | 0.99347 | 0.99532 | 0.99347 | **0.000** | 0.99442 | 8 | fail |
| 0.00050 | 2 | 0.99347 | 0.99532 | 0.99378 | **0.119** | 0.99442 | 8 | fail |
| 0.00100 | 1 | 0.99532 | 0.99532 | 0.99409 | **0.223** | 0.99627 | 8 | fail |
| 0.00200 | 1 | 0.99532 | 0.99532 | 0.99472 | **0.260** | 0.99720 | 8 | fail |
| 0.00500 | 0 | 1.00000 | 0.99532 | 0.99659 | **0.341** | 0.99347 | 8 | fail |

## Not reported, and why

Plan section 1.2 row (d), "best fixed depth with the best constant planes", needs the cost of a tree built from ONE pose-independent (axis, t) set. That number cannot be derived from the stored cost vectors -- it requires rebuilding the tree per view with the constant planes and re-tracing that view's rays -- so this audit does not print a number for it rather than estimating one.
