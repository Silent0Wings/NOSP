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
| budget 0.1x trace | 0.99753 | 12 | 6 | 0.99353 |
| budget 1x trace | 1.00000 | 18 | 0 | 1.00000 |
| budget 10x trace | 1.00000 | 18 | 0 | 1.01690 |

policy / SAH (flatbvh-sah; reported, not gated): budget 0.1x trace: time 0.9064-0.9975, trace 0.9112-0.9996; budget 1x trace: time 0.4498-0.9975, trace 0.9112-1.0878; budget 10x trace: time 0.4498-0.9975, trace 0.9112-1.0878.

## Which residency set each row

The worst scored ratio at each residency; nan means no cell of it was scored. The rebuild-every-frame column charges a whole build to one frame. Whether that column should decide a budget is part of the reading the owner has to confirm.

| budget | 1 frames | 200 frames | 3600 frames |
|---|---:|---:|---:|
| budget 0.1x trace | nan | 0.99492 | 0.99753 |
| budget 1x trace | 1.00000 | 0.99492 | 0.99753 |
| budget 10x trace | 1.00000 | 0.99492 | 0.99753 |

## What each cell measured

Ratios of pooled frame times, trace plus amortized build. `oracle` picks on the measured front. `train best` is the single structure the training views would have chosen. SAH is the `flatbvh-sah` entrant, and none of it decides anything.

| budget | budget ms | residency | split | seed | policy / best single (GATE) | best single | oracle / best single | train best / best single | policy / SAH, time | policy / SAH, trace only | picks |
|---|---:|---:|---|---:|---:|---|---:|---:|---:|---:|---|
| budget 0.1x trace | 0.07222 | 1 | interleaved | 1337 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.07222 | 200 | interleaved | 1337 | 0.96294 | `uniform-grid` | 0.96037 | 1.00000 | 0.90682 | 0.91240 | `tinybvh` 0.08, `flatbvh-sah` 0.18, `uniform-grid` 0.74 |
| budget 0.1x trace | 0.07222 | 3600 | interleaved | 1337 | 0.95986 | `uniform-grid` | 0.95680 | 1.00000 | 0.91193 | 0.91213 | `tinybvh` 0.18, `flatbvh-sah` 0.25, `uniform-grid` 0.56 |
| budget 1x trace | 0.72217 | 1 | interleaved | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.44978 | 0.95056 | `uniform-grid` 1.00 |
| budget 1x trace | 0.72217 | 200 | interleaved | 1337 | 0.96294 | `uniform-grid` | 0.96037 | 1.00000 | 0.90682 | 0.91240 | `tinybvh` 0.08, `flatbvh-sah` 0.18, `uniform-grid` 0.74 |
| budget 1x trace | 0.72217 | 3600 | interleaved | 1337 | 0.95986 | `uniform-grid` | 0.95680 | 1.00000 | 0.91193 | 0.91213 | `tinybvh` 0.18, `flatbvh-sah` 0.25, `uniform-grid` 0.56 |
| budget 10x trace | 7.22165 | 1 | interleaved | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.44978 | 0.95056 | `uniform-grid` 1.00 |
| budget 10x trace | 7.22165 | 200 | interleaved | 1337 | 0.96294 | `uniform-grid` | 0.96037 | 1.00000 | 0.90682 | 0.91240 | `tinybvh` 0.08, `flatbvh-sah` 0.18, `uniform-grid` 0.74 |
| budget 10x trace | 7.22165 | 3600 | interleaved | 1337 | 0.95986 | `uniform-grid` | 0.95680 | 1.00000 | 0.91193 | 0.91213 | `tinybvh` 0.18, `flatbvh-sah` 0.25, `uniform-grid` 0.56 |
| budget 0.1x trace | 0.07222 | 1 | interleaved | 7 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.07222 | 200 | interleaved | 7 | 0.96246 | `uniform-grid` | 0.96037 | 1.00000 | 0.90637 | 0.91195 | `tinybvh` 0.09, `flatbvh-sah` 0.17, `uniform-grid` 0.74 |
| budget 0.1x trace | 0.07222 | 3600 | interleaved | 7 | 0.95883 | `uniform-grid` | 0.95680 | 1.00000 | 0.91095 | 0.91119 | `bvh-index` 0.00, `tinybvh` 0.13, `flatbvh-sah` 0.23, `uniform-grid` 0.63 |
| budget 1x trace | 0.72217 | 1 | interleaved | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.44978 | 0.95056 | `uniform-grid` 1.00 |
| budget 1x trace | 0.72217 | 200 | interleaved | 7 | 0.96246 | `uniform-grid` | 0.96037 | 1.00000 | 0.90637 | 0.91195 | `tinybvh` 0.09, `flatbvh-sah` 0.17, `uniform-grid` 0.74 |
| budget 1x trace | 0.72217 | 3600 | interleaved | 7 | 0.95883 | `uniform-grid` | 0.95680 | 1.00000 | 0.91095 | 0.91119 | `bvh-index` 0.00, `tinybvh` 0.13, `flatbvh-sah` 0.23, `uniform-grid` 0.63 |
| budget 10x trace | 7.22165 | 1 | interleaved | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.44978 | 0.95056 | `uniform-grid` 1.00 |
| budget 10x trace | 7.22165 | 200 | interleaved | 7 | 0.96246 | `uniform-grid` | 0.96037 | 1.00000 | 0.90637 | 0.91195 | `tinybvh` 0.09, `flatbvh-sah` 0.17, `uniform-grid` 0.74 |
| budget 10x trace | 7.22165 | 3600 | interleaved | 7 | 0.95883 | `uniform-grid` | 0.95680 | 1.00000 | 0.91095 | 0.91119 | `bvh-index` 0.00, `tinybvh` 0.13, `flatbvh-sah` 0.23, `uniform-grid` 0.63 |
| budget 0.1x trace | 0.07222 | 1 | interleaved | 42 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.07222 | 200 | interleaved | 42 | 0.96292 | `uniform-grid` | 0.96037 | 1.00000 | 0.90680 | 0.91215 | `tinybvh` 0.10, `flatbvh-sah` 0.18, `uniform-grid` 0.72 |
| budget 0.1x trace | 0.07222 | 3600 | interleaved | 42 | 0.95945 | `uniform-grid` | 0.95680 | 1.00000 | 0.91154 | 0.91172 | `tinybvh` 0.19, `flatbvh-sah` 0.28, `uniform-grid` 0.52 |
| budget 1x trace | 0.72217 | 1 | interleaved | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.44978 | 0.95056 | `uniform-grid` 1.00 |
| budget 1x trace | 0.72217 | 200 | interleaved | 42 | 0.96292 | `uniform-grid` | 0.96037 | 1.00000 | 0.90680 | 0.91215 | `tinybvh` 0.10, `flatbvh-sah` 0.18, `uniform-grid` 0.72 |
| budget 1x trace | 0.72217 | 3600 | interleaved | 42 | 0.95945 | `uniform-grid` | 0.95680 | 1.00000 | 0.91154 | 0.91172 | `tinybvh` 0.19, `flatbvh-sah` 0.28, `uniform-grid` 0.52 |
| budget 10x trace | 7.22165 | 1 | interleaved | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.44978 | 0.95056 | `uniform-grid` 1.00 |
| budget 10x trace | 7.22165 | 200 | interleaved | 42 | 0.96292 | `uniform-grid` | 0.96037 | 1.00000 | 0.90680 | 0.91215 | `tinybvh` 0.10, `flatbvh-sah` 0.18, `uniform-grid` 0.72 |
| budget 10x trace | 7.22165 | 3600 | interleaved | 42 | 0.95945 | `uniform-grid` | 0.95680 | 1.00000 | 0.91154 | 0.91172 | `tinybvh` 0.19, `flatbvh-sah` 0.28, `uniform-grid` 0.52 |
| budget 0.1x trace | 0.07106 | 1 | cap_holdout | 1337 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.07106 | 200 | cap_holdout | 1337 | 0.99315 | `flatbvh-sah` | 0.98458 | 1.07672 | 0.99315 | 0.99752 | `tinybvh` 0.08, `flatbvh-sah` 0.45, `uniform-grid` 0.47 |
| budget 0.1x trace | 0.07106 | 3600 | cap_holdout | 1337 | 0.99569 | `flatbvh-sah` | 0.98704 | 1.08719 | 0.99569 | 0.99568 | `bvh-index` 0.04, `tinybvh` 0.16, `flatbvh-sah` 0.76, `uniform-grid` 0.05 |
| budget 1x trace | 0.71059 | 1 | cap_holdout | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.48024 | 1.08781 | `uniform-grid` 1.00 |
| budget 1x trace | 0.71059 | 200 | cap_holdout | 1337 | 0.99315 | `flatbvh-sah` | 0.98458 | 1.07672 | 0.99315 | 0.99752 | `tinybvh` 0.08, `flatbvh-sah` 0.45, `uniform-grid` 0.47 |
| budget 1x trace | 0.71059 | 3600 | cap_holdout | 1337 | 0.99569 | `flatbvh-sah` | 0.98704 | 1.08719 | 0.99569 | 0.99568 | `bvh-index` 0.04, `tinybvh` 0.16, `flatbvh-sah` 0.76, `uniform-grid` 0.05 |
| budget 10x trace | 7.10587 | 1 | cap_holdout | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.48024 | 1.08781 | `uniform-grid` 1.00 |
| budget 10x trace | 7.10587 | 200 | cap_holdout | 1337 | 0.99315 | `flatbvh-sah` | 0.98458 | 1.07672 | 0.99315 | 0.99752 | `tinybvh` 0.08, `flatbvh-sah` 0.45, `uniform-grid` 0.47 |
| budget 10x trace | 7.10587 | 3600 | cap_holdout | 1337 | 0.99569 | `flatbvh-sah` | 0.98704 | 1.08719 | 0.99569 | 0.99568 | `bvh-index` 0.04, `tinybvh` 0.16, `flatbvh-sah` 0.76, `uniform-grid` 0.05 |
| budget 0.1x trace | 0.07106 | 1 | cap_holdout | 7 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.07106 | 200 | cap_holdout | 7 | 0.99374 | `flatbvh-sah` | 0.98458 | 1.07672 | 0.99374 | 0.99800 | `tinybvh` 0.08, `flatbvh-sah` 0.46, `uniform-grid` 0.46 |
| budget 0.1x trace | 0.07106 | 3600 | cap_holdout | 7 | 0.99617 | `flatbvh-sah` | 0.98704 | 1.08719 | 0.99617 | 0.99625 | `bvh-index` 0.00, `tinybvh` 0.12, `flatbvh-sah` 0.69, `uniform-grid` 0.19 |
| budget 1x trace | 0.71059 | 1 | cap_holdout | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.48024 | 1.08781 | `uniform-grid` 1.00 |
| budget 1x trace | 0.71059 | 200 | cap_holdout | 7 | 0.99374 | `flatbvh-sah` | 0.98458 | 1.07672 | 0.99374 | 0.99800 | `tinybvh` 0.08, `flatbvh-sah` 0.46, `uniform-grid` 0.46 |
| budget 1x trace | 0.71059 | 3600 | cap_holdout | 7 | 0.99617 | `flatbvh-sah` | 0.98704 | 1.08719 | 0.99617 | 0.99625 | `bvh-index` 0.00, `tinybvh` 0.12, `flatbvh-sah` 0.69, `uniform-grid` 0.19 |
| budget 10x trace | 7.10587 | 1 | cap_holdout | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.48024 | 1.08781 | `uniform-grid` 1.00 |
| budget 10x trace | 7.10587 | 200 | cap_holdout | 7 | 0.99374 | `flatbvh-sah` | 0.98458 | 1.07672 | 0.99374 | 0.99800 | `tinybvh` 0.08, `flatbvh-sah` 0.46, `uniform-grid` 0.46 |
| budget 10x trace | 7.10587 | 3600 | cap_holdout | 7 | 0.99617 | `flatbvh-sah` | 0.98704 | 1.08719 | 0.99617 | 0.99625 | `bvh-index` 0.00, `tinybvh` 0.12, `flatbvh-sah` 0.69, `uniform-grid` 0.19 |
| budget 0.1x trace | 0.07106 | 1 | cap_holdout | 42 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.07106 | 200 | cap_holdout | 42 | 0.99492 | `flatbvh-sah` | 0.98458 | 1.07672 | 0.99492 | 0.99960 | `tinybvh` 0.03, `flatbvh-sah` 0.49, `uniform-grid` 0.48 |
| budget 0.1x trace | 0.07106 | 3600 | cap_holdout | 42 | 0.99753 | `flatbvh-sah` | 0.98704 | 1.08719 | 0.99753 | 0.99765 | `tinybvh` 0.09, `flatbvh-sah` 0.66, `uniform-grid` 0.25 |
| budget 1x trace | 0.71059 | 1 | cap_holdout | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.48024 | 1.08781 | `uniform-grid` 1.00 |
| budget 1x trace | 0.71059 | 200 | cap_holdout | 42 | 0.99492 | `flatbvh-sah` | 0.98458 | 1.07672 | 0.99492 | 0.99960 | `tinybvh` 0.03, `flatbvh-sah` 0.49, `uniform-grid` 0.48 |
| budget 1x trace | 0.71059 | 3600 | cap_holdout | 42 | 0.99753 | `flatbvh-sah` | 0.98704 | 1.08719 | 0.99753 | 0.99765 | `tinybvh` 0.09, `flatbvh-sah` 0.66, `uniform-grid` 0.25 |
| budget 10x trace | 7.10587 | 1 | cap_holdout | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.48024 | 1.08781 | `uniform-grid` 1.00 |
| budget 10x trace | 7.10587 | 200 | cap_holdout | 42 | 0.99492 | `flatbvh-sah` | 0.98458 | 1.07672 | 0.99492 | 0.99960 | `tinybvh` 0.03, `flatbvh-sah` 0.49, `uniform-grid` 0.48 |
| budget 10x trace | 7.10587 | 3600 | cap_holdout | 42 | 0.99753 | `flatbvh-sah` | 0.98704 | 1.08719 | 0.99753 | 0.99765 | `tinybvh` 0.09, `flatbvh-sah` 0.66, `uniform-grid` 0.25 |

## Measured on a machine that passed the preflight

Time per composite unit used by the gate: 13.131 ns (the median of the column below). One thread, the uncounted kernel. A build holds the structure's own build and its translation to the counted form.

| entrant | build ms, median | build ms, spread | trace ns per composite unit |
|---|---:|---:|---:|
| `bruteforce` | 0.0155 | 0.0082 - 0.0214 | 13.131 |
| `bvh-index` | 2.3876 | 2.1822 - 2.4745 | 13.159 |
| `tinybvh` | 2.4848 | 2.3875 - 2.5914 | 12.202 |
| `flatbvh-sah` | 1.9574 | 1.7597 - 2.0457 | 12.468 |
| `uniform-grid` | 0.4997 | 0.4538 - 0.5214 | 18.980 |
| `rtree` | 17.7706 | 17.6360 - 17.8581 | 13.134 |
| `pca-oriented` | 1.5975 | 1.5310 - 1.6487 | 11.927 |

## What this does not say

- Memory of the structures: **not measured**. nosp_structsel records none, and no number stands in for it (rule 9). It is in no frame time.
- An orbit view is not a path. A cell charges a view's own trace for the whole residency; idea 45 is where a path is traced.
- A frame is one view's ray grid. More rays per frame scale the trace and not the build, so the same residency weighs a build less.
- A timed structure is traversed by the one common kernel, not by its library's own traversal.
