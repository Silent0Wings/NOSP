# Depth-budget headroom audit (`.nospdp`, Model 3)

Question: **is choosing the split depth PER VIEW worth anything over fixing one depth for every view?**

- views: 6000 (6000 usable)
- gate: gain >= 1.0 % over the best fixed depth on >= 2 shells, for some lambda
- best fixed depth (pooled): D = 3 (mean C/C_SAH 0.95520)
- **verdict: NOTHING TO LEARN: the best lambda (0.00200) clears 1.0 % over the best fixed depth on only 0 shell(s) (need 2); pooled gain 0.536 %. The depth head is not worth training on this dataset.**

## Pooled

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.95520 | 0.95985 | 0.95077 | **0.443** | 0.96822 | 6000 | fail |
| 0.00050 | 2 | 0.95528 | 0.95985 | 0.95228 | **0.450** | 0.96837 | 6000 | fail |
| 0.00100 | 2 | 0.95528 | 0.95985 | 0.95361 | **0.467** | 0.96825 | 6000 | fail |
| 0.00200 | 2 | 0.95528 | 0.95985 | 0.95592 | **0.536** | 0.96763 | 6000 | fail |
| 0.00500 | 1 | 0.95985 | 0.95985 | 0.96105 | **0.380** | 0.96746 | 6000 | fail |

## Per distance shell


### shell 0 (mean radius 0.6239, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 3 | 0.89597 | 0.92909 | 0.89584 | **0.014** | 0.93368 | 1000 | fail |
| 0.00050 | 3 | 0.89597 | 0.92909 | 0.89879 | **0.068** | 0.93666 | 1000 | fail |
| 0.00100 | 3 | 0.89597 | 0.92909 | 0.90161 | **0.136** | 0.93455 | 1000 | fail |
| 0.00200 | 3 | 0.89597 | 0.92909 | 0.90674 | **0.324** | 0.93377 | 1000 | fail |
| 0.00500 | 2 | 0.90719 | 0.92909 | 0.91811 | **0.408** | 0.93282 | 1000 | fail |

### shell 1 (mean radius 0.9359, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 2 | 0.93261 | 0.93781 | 0.93025 | **0.236** | 0.95172 | 1000 | fail |
| 0.00050 | 2 | 0.93261 | 0.93781 | 0.93176 | **0.235** | 0.95327 | 1000 | fail |
| 0.00100 | 2 | 0.93261 | 0.93781 | 0.93304 | **0.258** | 0.95281 | 1000 | fail |
| 0.00200 | 2 | 0.93261 | 0.93781 | 0.93528 | **0.333** | 0.95087 | 1000 | fail |
| 0.00500 | 1 | 0.93781 | 0.93781 | 0.94035 | **0.247** | 0.95043 | 1000 | fail |

### shell 2 (mean radius 1.5598, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 2 | 0.94801 | 0.94909 | 0.94376 | **0.425** | 0.96219 | 1000 | fail |
| 0.00050 | 2 | 0.94801 | 0.94909 | 0.94490 | **0.461** | 0.96356 | 1000 | fail |
| 0.00100 | 1 | 0.94909 | 0.94909 | 0.94602 | **0.407** | 0.96328 | 1000 | fail |
| 0.00200 | 1 | 0.94909 | 0.94909 | 0.94806 | **0.303** | 0.96229 | 1000 | fail |
| 0.00500 | 1 | 0.94909 | 0.94909 | 0.95278 | **0.131** | 0.96193 | 1000 | fail |

### shell 3 (mean radius 3.1195, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.96821 | 0.96821 | 0.96385 | **0.436** | 0.97788 | 1000 | fail |
| 0.00050 | 1 | 0.96821 | 0.96821 | 0.96499 | **0.372** | 0.97854 | 1000 | fail |
| 0.00100 | 1 | 0.96821 | 0.96821 | 0.96605 | **0.315** | 0.97775 | 1000 | fail |
| 0.00200 | 1 | 0.96821 | 0.96821 | 0.96792 | **0.228** | 0.97759 | 1000 | fail |
| 0.00500 | 1 | 0.96821 | 0.96821 | 0.97228 | **0.092** | 0.97737 | 1000 | fail |

### shell 4 (mean radius 6.2390, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.98326 | 0.98326 | 0.98033 | **0.294** | 0.98806 | 1000 | fail |
| 0.00050 | 1 | 0.98326 | 0.98326 | 0.98166 | **0.211** | 0.98848 | 1000 | fail |
| 0.00100 | 1 | 0.98326 | 0.98326 | 0.98269 | **0.157** | 0.98795 | 1000 | fail |
| 0.00200 | 1 | 0.98326 | 0.98326 | 0.98423 | **0.103** | 0.98779 | 1000 | fail |
| 0.00500 | 1 | 0.98326 | 0.98326 | 0.98733 | **0.093** | 0.98792 | 1000 | fail |

### shell 5 (mean radius 12.4781, 1000 views)

| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | gain % | random mean | views | gate (>= 1.0 %) |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.00000 | 1 | 0.99165 | 0.99165 | 0.99060 | **0.105** | 0.99394 | 1000 | fail |
| 0.00050 | 1 | 0.99165 | 0.99165 | 0.99158 | **0.057** | 0.99417 | 1000 | fail |
| 0.00100 | 1 | 0.99165 | 0.99165 | 0.99226 | **0.039** | 0.99394 | 1000 | fail |
| 0.00200 | 1 | 0.99165 | 0.99165 | 0.99329 | **0.036** | 0.99409 | 1000 | fail |
| 0.00500 | 1 | 0.99165 | 0.99165 | 0.99545 | **0.119** | 0.99396 | 1000 | fail |

## Not reported, and why

Plan section 1.2 row (d), "best fixed depth with the best constant planes", needs the cost of a tree built from ONE pose-independent (axis, t) set. That number cannot be derived from the stored cost vectors -- it requires rebuilding the tree per view with the constant planes and re-tracing that view's rays -- so this audit does not print a number for it rather than estimating one.
