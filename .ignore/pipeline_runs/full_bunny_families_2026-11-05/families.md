# Split-family comparison

Source: `C:\Users\Gica\Github_Clones\NOSP-\.ignore\pipeline_runs\full_bunny_families_2026-11-05\dataset.nospds`, 1000 views. Costs are the shared composite traversal cost; +inf candidates are excluded. Ties: within 0.1 % of the view's best.

## Full budget

| family | candidates | valid views | mean oracle cost | mean headroom vs SAH % | outright wins | shared wins | best fixed candidate | its mean cost | view dependence % |
|---|---|---|---|---|---|---|---|---|---|
| axis | 153 | 1000 | 39466.1420 | 0.679 | 971 | 17 | 73 | 39728.1968 | 0.660 |
| camera_frame | 75 | 1000 | 40467.1660 | -1.805 | 12 | 17 | 66 | 42339.8168 | 4.423 |
| pca | 75 | 1000 | 41043.6312 | -3.304 | 0 | 0 | 16 | 41294.6936 | 0.608 |

Equal budget: every family subsampled deterministically (evenly spaced) to 75 candidates.

## Equal budget

| family | candidates | valid views | mean oracle cost | mean headroom vs SAH % | outright wins | shared wins | best fixed candidate | its mean cost | view dependence % |
|---|---|---|---|---|---|---|---|---|---|
| axis | 75 | 1000 | 39623.2844 | 0.284 | 923 | 24 | 74 | 40071.9116 | 1.120 |
| camera_frame | 75 | 1000 | 40467.1660 | -1.805 | 53 | 24 | 66 | 42339.8168 | 4.423 |
| pca | 75 | 1000 | 41043.6312 | -3.304 | 0 | 0 | 16 | 41294.6936 | 0.608 |

## Verdict

- At full budget, axis has the lowest mean oracle cost (39466.1420) and wins 971 of 1000 views outright.
- At equal budget (75 candidates each), axis has the lowest mean oracle cost (39623.2844) and wins 923 of 1000 views outright.
- The most view-dependent family is camera_frame: its per-view oracle beats its best single fixed candidate by 4.423% on average (the most a view-conditioned model choosing within it could gain).

## Guard check

Every family's per-view winner re-classified at its regenerated pose against the 5 % guard: 3000 winners over 1000 views, 0 violations.
