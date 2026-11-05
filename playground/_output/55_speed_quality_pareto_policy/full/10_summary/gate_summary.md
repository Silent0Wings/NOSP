# 55_speed_quality_pareto_policy - gate summary (full run)

sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\55_speed_quality_pareto_policy\full\02_select\structures.nospstruct`  
seeds: [1337, 7, 42], splits: ['interleaved', 'cap_holdout'], epochs: 60  
budgets: [0.1, 1.0, 10.0] x the fold's best mean frame trace on its training views; residencies: [1, 200, 3600] frames  
gate: for every budget: pooled policy time / pooled time of the best single structure within that budget on the held-out views <= 0.985  
PROVISIONAL: the gate's thresholds await owner confirmation.  
gate reading (implementer's, the plan leaves it open): a budget's row is its worst scored residency x split x seed cell, and a cell where fewer than two structures fit is reported, not scored.

**Verdict: FAIL - 0/3 budgets pass**

| budget | worst ratio (GATE) | scored cells | unscored cells | worst ratio, own factors (reported) |
|---|---:|---:|---:|---:|
| budget 0.1x trace | 0.99753 | 12 | 6 | 0.99457 |
| budget 1x trace | 1.00000 | 18 | 0 | 1.00000 |
| budget 10x trace | 1.00000 | 18 | 0 | 1.01273 |

policy / SAH (flatbvh-sah; reported, not gated): budget 0.1x trace: time 0.9065-0.9975, trace 0.9112-0.9996; budget 1x trace: time 0.4475-0.9975, trace 0.9112-1.0878; budget 10x trace: time 0.4475-0.9975, trace 0.9112-1.0878.

## Which residency set each row

The worst scored ratio at each residency; nan means no cell of it was scored. The rebuild-every-frame column charges a whole build to one frame. Whether that column should decide a budget is part of the reading the owner has to confirm.

| budget | 1 frames | 200 frames | 3600 frames |
|---|---:|---:|---:|
| budget 0.1x trace | nan | 0.99498 | 0.99753 |
| budget 1x trace | 1.00000 | 0.99498 | 0.99753 |
| budget 10x trace | 1.00000 | 0.99498 | 0.99753 |

## What each cell measured

Ratios of pooled frame times, trace plus amortized build. `oracle` picks on the measured front. `train best` is the single structure the training views would have chosen. SAH is the `flatbvh-sah` entrant, and none of it decides anything.

| budget | budget ms | residency | split | seed | policy / best single (GATE) | best single | oracle / best single | train best / best single | policy / SAH, time | policy / SAH, trace only | picks |
|---|---:|---:|---|---:|---:|---|---:|---:|---:|---:|---|
| budget 0.1x trace | 0.07076 | 1 | interleaved | 1337 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.07076 | 200 | interleaved | 1337 | 0.96296 | `uniform-grid` | 0.96042 | 1.00000 | 0.90691 | 0.91241 | `tinybvh` 0.08, `flatbvh-sah` 0.19, `uniform-grid` 0.74 |
| budget 0.1x trace | 0.07076 | 3600 | interleaved | 1337 | 0.95987 | `uniform-grid` | 0.95680 | 1.00000 | 0.91194 | 0.91213 | `tinybvh` 0.18, `flatbvh-sah` 0.25, `uniform-grid` 0.56 |
| budget 1x trace | 0.70759 | 1 | interleaved | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.44748 | 0.95056 | `uniform-grid` 1.00 |
| budget 1x trace | 0.70759 | 200 | interleaved | 1337 | 0.96296 | `uniform-grid` | 0.96042 | 1.00000 | 0.90691 | 0.91241 | `tinybvh` 0.08, `flatbvh-sah` 0.19, `uniform-grid` 0.74 |
| budget 1x trace | 0.70759 | 3600 | interleaved | 1337 | 0.95987 | `uniform-grid` | 0.95680 | 1.00000 | 0.91194 | 0.91213 | `tinybvh` 0.18, `flatbvh-sah` 0.25, `uniform-grid` 0.56 |
| budget 10x trace | 7.07590 | 1 | interleaved | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.44748 | 0.95056 | `uniform-grid` 1.00 |
| budget 10x trace | 7.07590 | 200 | interleaved | 1337 | 0.96296 | `uniform-grid` | 0.96042 | 1.00000 | 0.90691 | 0.91241 | `tinybvh` 0.08, `flatbvh-sah` 0.19, `uniform-grid` 0.74 |
| budget 10x trace | 7.07590 | 3600 | interleaved | 1337 | 0.95987 | `uniform-grid` | 0.95680 | 1.00000 | 0.91194 | 0.91213 | `tinybvh` 0.18, `flatbvh-sah` 0.25, `uniform-grid` 0.56 |
| budget 0.1x trace | 0.07076 | 1 | interleaved | 7 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.07076 | 200 | interleaved | 7 | 0.96250 | `uniform-grid` | 0.96042 | 1.00000 | 0.90647 | 0.91194 | `tinybvh` 0.09, `flatbvh-sah` 0.17, `uniform-grid` 0.74 |
| budget 0.1x trace | 0.07076 | 3600 | interleaved | 7 | 0.95883 | `uniform-grid` | 0.95680 | 1.00000 | 0.91095 | 0.91119 | `bvh-index` 0.00, `tinybvh` 0.13, `flatbvh-sah` 0.23, `uniform-grid` 0.63 |
| budget 1x trace | 0.70759 | 1 | interleaved | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.44748 | 0.95056 | `uniform-grid` 1.00 |
| budget 1x trace | 0.70759 | 200 | interleaved | 7 | 0.96250 | `uniform-grid` | 0.96042 | 1.00000 | 0.90647 | 0.91194 | `tinybvh` 0.09, `flatbvh-sah` 0.17, `uniform-grid` 0.74 |
| budget 1x trace | 0.70759 | 3600 | interleaved | 7 | 0.95883 | `uniform-grid` | 0.95680 | 1.00000 | 0.91095 | 0.91119 | `bvh-index` 0.00, `tinybvh` 0.13, `flatbvh-sah` 0.23, `uniform-grid` 0.63 |
| budget 10x trace | 7.07590 | 1 | interleaved | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.44748 | 0.95056 | `uniform-grid` 1.00 |
| budget 10x trace | 7.07590 | 200 | interleaved | 7 | 0.96250 | `uniform-grid` | 0.96042 | 1.00000 | 0.90647 | 0.91194 | `tinybvh` 0.09, `flatbvh-sah` 0.17, `uniform-grid` 0.74 |
| budget 10x trace | 7.07590 | 3600 | interleaved | 7 | 0.95883 | `uniform-grid` | 0.95680 | 1.00000 | 0.91095 | 0.91119 | `bvh-index` 0.00, `tinybvh` 0.13, `flatbvh-sah` 0.23, `uniform-grid` 0.63 |
| budget 0.1x trace | 0.07076 | 1 | interleaved | 42 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.07076 | 200 | interleaved | 42 | 0.96301 | `uniform-grid` | 0.96042 | 1.00000 | 0.90695 | 0.91219 | `tinybvh` 0.10, `flatbvh-sah` 0.18, `uniform-grid` 0.72 |
| budget 0.1x trace | 0.07076 | 3600 | interleaved | 42 | 0.95946 | `uniform-grid` | 0.95680 | 1.00000 | 0.91155 | 0.91172 | `tinybvh` 0.19, `flatbvh-sah` 0.29, `uniform-grid` 0.53 |
| budget 1x trace | 0.70759 | 1 | interleaved | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.44748 | 0.95056 | `uniform-grid` 1.00 |
| budget 1x trace | 0.70759 | 200 | interleaved | 42 | 0.96301 | `uniform-grid` | 0.96042 | 1.00000 | 0.90695 | 0.91219 | `tinybvh` 0.10, `flatbvh-sah` 0.18, `uniform-grid` 0.72 |
| budget 1x trace | 0.70759 | 3600 | interleaved | 42 | 0.95946 | `uniform-grid` | 0.95680 | 1.00000 | 0.91155 | 0.91172 | `tinybvh` 0.19, `flatbvh-sah` 0.29, `uniform-grid` 0.53 |
| budget 10x trace | 7.07590 | 1 | interleaved | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.44748 | 0.95056 | `uniform-grid` 1.00 |
| budget 10x trace | 7.07590 | 200 | interleaved | 42 | 0.96301 | `uniform-grid` | 0.96042 | 1.00000 | 0.90695 | 0.91219 | `tinybvh` 0.10, `flatbvh-sah` 0.18, `uniform-grid` 0.72 |
| budget 10x trace | 7.07590 | 3600 | interleaved | 42 | 0.95946 | `uniform-grid` | 0.95680 | 1.00000 | 0.91155 | 0.91172 | `tinybvh` 0.19, `flatbvh-sah` 0.29, `uniform-grid` 0.53 |
| budget 0.1x trace | 0.06962 | 1 | cap_holdout | 1337 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06962 | 200 | cap_holdout | 1337 | 0.99349 | `flatbvh-sah` | 0.98474 | 1.07682 | 0.99349 | 0.99778 | `tinybvh` 0.07, `flatbvh-sah` 0.46, `uniform-grid` 0.47 |
| budget 0.1x trace | 0.06962 | 3600 | cap_holdout | 1337 | 0.99575 | `flatbvh-sah` | 0.98705 | 1.08719 | 0.99575 | 0.99573 | `bvh-index` 0.04, `tinybvh` 0.16, `flatbvh-sah` 0.76, `uniform-grid` 0.05 |
| budget 1x trace | 0.69624 | 1 | cap_holdout | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.47829 | 1.08781 | `uniform-grid` 1.00 |
| budget 1x trace | 0.69624 | 200 | cap_holdout | 1337 | 0.99349 | `flatbvh-sah` | 0.98474 | 1.07682 | 0.99349 | 0.99778 | `tinybvh` 0.07, `flatbvh-sah` 0.46, `uniform-grid` 0.47 |
| budget 1x trace | 0.69624 | 3600 | cap_holdout | 1337 | 0.99575 | `flatbvh-sah` | 0.98705 | 1.08719 | 0.99575 | 0.99573 | `bvh-index` 0.04, `tinybvh` 0.16, `flatbvh-sah` 0.76, `uniform-grid` 0.05 |
| budget 10x trace | 6.96244 | 1 | cap_holdout | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.47829 | 1.08781 | `uniform-grid` 1.00 |
| budget 10x trace | 6.96244 | 200 | cap_holdout | 1337 | 0.99349 | `flatbvh-sah` | 0.98474 | 1.07682 | 0.99349 | 0.99778 | `tinybvh` 0.07, `flatbvh-sah` 0.46, `uniform-grid` 0.47 |
| budget 10x trace | 6.96244 | 3600 | cap_holdout | 1337 | 0.99575 | `flatbvh-sah` | 0.98705 | 1.08719 | 0.99575 | 0.99573 | `bvh-index` 0.04, `tinybvh` 0.16, `flatbvh-sah` 0.76, `uniform-grid` 0.05 |
| budget 0.1x trace | 0.06962 | 1 | cap_holdout | 7 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06962 | 200 | cap_holdout | 7 | 0.99386 | `flatbvh-sah` | 0.98474 | 1.07682 | 0.99386 | 0.99802 | `tinybvh` 0.08, `flatbvh-sah` 0.47, `uniform-grid` 0.46 |
| budget 0.1x trace | 0.06962 | 3600 | cap_holdout | 7 | 0.99618 | `flatbvh-sah` | 0.98705 | 1.08719 | 0.99618 | 0.99625 | `bvh-index` 0.00, `tinybvh` 0.12, `flatbvh-sah` 0.69, `uniform-grid` 0.19 |
| budget 1x trace | 0.69624 | 1 | cap_holdout | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.47829 | 1.08781 | `uniform-grid` 1.00 |
| budget 1x trace | 0.69624 | 200 | cap_holdout | 7 | 0.99386 | `flatbvh-sah` | 0.98474 | 1.07682 | 0.99386 | 0.99802 | `tinybvh` 0.08, `flatbvh-sah` 0.47, `uniform-grid` 0.46 |
| budget 1x trace | 0.69624 | 3600 | cap_holdout | 7 | 0.99618 | `flatbvh-sah` | 0.98705 | 1.08719 | 0.99618 | 0.99625 | `bvh-index` 0.00, `tinybvh` 0.12, `flatbvh-sah` 0.69, `uniform-grid` 0.19 |
| budget 10x trace | 6.96244 | 1 | cap_holdout | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.47829 | 1.08781 | `uniform-grid` 1.00 |
| budget 10x trace | 6.96244 | 200 | cap_holdout | 7 | 0.99386 | `flatbvh-sah` | 0.98474 | 1.07682 | 0.99386 | 0.99802 | `tinybvh` 0.08, `flatbvh-sah` 0.47, `uniform-grid` 0.46 |
| budget 10x trace | 6.96244 | 3600 | cap_holdout | 7 | 0.99618 | `flatbvh-sah` | 0.98705 | 1.08719 | 0.99618 | 0.99625 | `bvh-index` 0.00, `tinybvh` 0.12, `flatbvh-sah` 0.69, `uniform-grid` 0.19 |
| budget 0.1x trace | 0.06962 | 1 | cap_holdout | 42 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06962 | 200 | cap_holdout | 42 | 0.99498 | `flatbvh-sah` | 0.98474 | 1.07682 | 0.99498 | 0.99960 | `tinybvh` 0.03, `flatbvh-sah` 0.49, `uniform-grid` 0.48 |
| budget 0.1x trace | 0.06962 | 3600 | cap_holdout | 42 | 0.99753 | `flatbvh-sah` | 0.98705 | 1.08719 | 0.99753 | 0.99765 | `tinybvh` 0.09, `flatbvh-sah` 0.66, `uniform-grid` 0.25 |
| budget 1x trace | 0.69624 | 1 | cap_holdout | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.47829 | 1.08781 | `uniform-grid` 1.00 |
| budget 1x trace | 0.69624 | 200 | cap_holdout | 42 | 0.99498 | `flatbvh-sah` | 0.98474 | 1.07682 | 0.99498 | 0.99960 | `tinybvh` 0.03, `flatbvh-sah` 0.49, `uniform-grid` 0.48 |
| budget 1x trace | 0.69624 | 3600 | cap_holdout | 42 | 0.99753 | `flatbvh-sah` | 0.98705 | 1.08719 | 0.99753 | 0.99765 | `tinybvh` 0.09, `flatbvh-sah` 0.66, `uniform-grid` 0.25 |
| budget 10x trace | 6.96244 | 1 | cap_holdout | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.47829 | 1.08781 | `uniform-grid` 1.00 |
| budget 10x trace | 6.96244 | 200 | cap_holdout | 42 | 0.99498 | `flatbvh-sah` | 0.98474 | 1.07682 | 0.99498 | 0.99960 | `tinybvh` 0.03, `flatbvh-sah` 0.49, `uniform-grid` 0.48 |
| budget 10x trace | 6.96244 | 3600 | cap_holdout | 42 | 0.99753 | `flatbvh-sah` | 0.98705 | 1.08719 | 0.99753 | 0.99765 | `tinybvh` 0.09, `flatbvh-sah` 0.66, `uniform-grid` 0.25 |

## Measured on a machine that passed the preflight

Time per composite unit used by the gate: 12.866 ns (the median of the column below). One thread, the uncounted kernel. A build holds the structure's own build and its translation to the counted form.

| entrant | build ms, median | build ms, spread | trace ns per composite unit |
|---|---:|---:|---:|
| `bruteforce` | 0.0154 | 0.0093 - 0.0232 | 12.866 |
| `bvh-index` | 2.3708 | 2.2848 - 2.5580 | 13.272 |
| `tinybvh` | 2.5141 | 2.3992 - 2.7154 | 12.287 |
| `flatbvh-sah` | 1.8857 | 1.8220 - 2.0494 | 12.473 |
| `uniform-grid` | 0.4691 | 0.4453 - 0.6629 | 19.060 |
| `rtree` | 17.1587 | 16.8578 - 18.4641 | 13.191 |
| `pca-oriented` | 1.5551 | 1.5170 - 1.7336 | 11.909 |

## What this does not say

- Memory of the structures: **not measured**. nosp_structsel records none, and no number stands in for it (rule 9). It is in no frame time.
- An orbit view is not a path. A cell charges a view's own trace for the whole residency; idea 45 is where a path is traced.
- A frame is one view's ray grid. More rays per frame scale the trace and not the build, so the same residency weighs a build less.
- A timed structure is traversed by the one common kernel, not by its library's own traversal.
