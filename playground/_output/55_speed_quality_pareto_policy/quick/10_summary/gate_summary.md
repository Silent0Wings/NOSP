# 55_speed_quality_pareto_policy - gate summary (quick run)

sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\55_speed_quality_pareto_policy\quick\02_select\structures.nospstruct`  
seeds: [1337, 7], splits: ['interleaved', 'cap_holdout'], epochs: 2  
budgets: [0.1, 1.0, 10.0] x the fold's best mean frame trace on its training views; residencies: [1, 200, 3600] frames  
gate: for every budget: pooled policy time / pooled time of the best single structure within that budget on the held-out views <= 0.985  
PROVISIONAL: the gate's thresholds await owner confirmation.  
gate reading (implementer's, the plan leaves it open): a budget's row is its worst scored residency x split x seed cell, and a cell where fewer than two structures fit is reported, not scored.

**Verdict: FAIL - 0/3 budgets pass**

| budget | worst ratio (GATE) | scored cells | unscored cells | worst ratio, own factors (reported) |
|---|---:|---:|---:|---:|
| budget 0.1x trace | 1.06920 | 8 | 4 | 1.10862 |
| budget 1x trace | 1.09209 | 8 | 4 | 1.10862 |
| budget 10x trace | 1.09209 | 12 | 0 | 1.10862 |

policy / SAH (flatbvh-sah; reported, not gated): budget 0.1x trace: time 0.8634-1.0692, trace 0.9548-1.0767; budget 1x trace: time 0.8634-1.0692, trace 0.9548-1.0767; budget 10x trace: time 0.2850-1.0692, trace 0.9548-1.0767.

## Which residency set each row

The worst scored ratio at each residency; nan means no cell of it was scored. The rebuild-every-frame column charges a whole build to one frame. Whether that column should decide a budget is part of the reading the owner has to confirm.

| budget | 1 frames | 200 frames | 3600 frames |
|---|---:|---:|---:|
| budget 0.1x trace | nan | 1.00000 | 1.06920 |
| budget 1x trace | nan | 1.09209 | 1.06920 |
| budget 10x trace | 1.00000 | 1.09209 | 1.06920 |

## What each cell measured

Ratios of pooled frame times, trace plus amortized build. `oracle` picks on the measured front. `train best` is the single structure the training views would have chosen. SAH is the `flatbvh-sah` entrant, and none of it decides anything.

| budget | budget ms | residency | split | seed | policy / best single (GATE) | best single | oracle / best single | train best / best single | policy / SAH, time | policy / SAH, trace only | picks |
|---|---:|---:|---|---:|---:|---|---:|---:|---:|---:|---|
| budget 0.1x trace | 0.00563 | 1 | interleaved | 1337 | not scored: nothing fits | | | | | | |
| budget 0.1x trace | 0.00563 | 200 | interleaved | 1337 | 1.00000 | `uniform-grid` | 0.99784 | 1.00000 | 0.86344 | 0.95483 | `uniform-grid` 1.00 |
| budget 0.1x trace | 0.00563 | 3600 | interleaved | 1337 | 1.00212 | `uniform-grid` | 0.97205 | 1.00000 | 0.95105 | 0.95531 | `flatbvh-sah` 0.25, `uniform-grid` 0.75 |
| budget 1x trace | 0.05627 | 1 | interleaved | 1337 | not scored: `bruteforce` fits | | | | | | |
| budget 1x trace | 0.05627 | 200 | interleaved | 1337 | 1.00000 | `uniform-grid` | 0.98597 | 1.00000 | 0.86344 | 0.95483 | `uniform-grid` 1.00 |
| budget 1x trace | 0.05627 | 3600 | interleaved | 1337 | 1.00212 | `uniform-grid` | 0.97205 | 1.00000 | 0.95105 | 0.95531 | `flatbvh-sah` 0.25, `uniform-grid` 0.75 |
| budget 10x trace | 0.56270 | 1 | interleaved | 1337 | 1.00000 | `uniform-grid` | 0.86887 | 1.00000 | 0.28499 | 0.95483 | `uniform-grid` 1.00 |
| budget 10x trace | 0.56270 | 200 | interleaved | 1337 | 1.00000 | `uniform-grid` | 0.98597 | 1.00000 | 0.86344 | 0.95483 | `uniform-grid` 1.00 |
| budget 10x trace | 0.56270 | 3600 | interleaved | 1337 | 1.00212 | `uniform-grid` | 0.97205 | 1.00000 | 0.95105 | 0.95531 | `flatbvh-sah` 0.25, `uniform-grid` 0.75 |
| budget 0.1x trace | 0.00563 | 1 | interleaved | 7 | not scored: nothing fits | | | | | | |
| budget 0.1x trace | 0.00563 | 200 | interleaved | 7 | 1.00000 | `uniform-grid` | 0.99784 | 1.00000 | 0.86344 | 0.95483 | `uniform-grid` 1.00 |
| budget 0.1x trace | 0.00563 | 3600 | interleaved | 7 | 1.05370 | `uniform-grid` | 0.97205 | 1.00000 | 1.00000 | 1.00000 | `flatbvh-sah` 1.00 |
| budget 1x trace | 0.05627 | 1 | interleaved | 7 | not scored: `bruteforce` fits | | | | | | |
| budget 1x trace | 0.05627 | 200 | interleaved | 7 | 1.09209 | `uniform-grid` | 0.98597 | 1.00000 | 0.94296 | 0.99972 | `flatbvh-sah` 0.42, `uniform-grid` 0.58 |
| budget 1x trace | 0.05627 | 3600 | interleaved | 7 | 1.05370 | `uniform-grid` | 0.97205 | 1.00000 | 1.00000 | 1.00000 | `flatbvh-sah` 1.00 |
| budget 10x trace | 0.56270 | 1 | interleaved | 7 | 1.00000 | `uniform-grid` | 0.86887 | 1.00000 | 0.28499 | 0.95483 | `uniform-grid` 1.00 |
| budget 10x trace | 0.56270 | 200 | interleaved | 7 | 1.09209 | `uniform-grid` | 0.98597 | 1.00000 | 0.94296 | 0.99972 | `flatbvh-sah` 0.42, `uniform-grid` 0.58 |
| budget 10x trace | 0.56270 | 3600 | interleaved | 7 | 1.05370 | `uniform-grid` | 0.97205 | 1.00000 | 1.00000 | 1.00000 | `flatbvh-sah` 1.00 |
| budget 0.1x trace | 0.00561 | 1 | cap_holdout | 1337 | not scored: nothing fits | | | | | | |
| budget 0.1x trace | 0.00561 | 200 | cap_holdout | 1337 | 1.00000 | `uniform-grid` | 0.99580 | 1.00000 | 0.96057 | 1.07665 | `uniform-grid` 1.00 |
| budget 0.1x trace | 0.00561 | 3600 | cap_holdout | 1337 | 1.06920 | `flatbvh-sah` | 0.97908 | 1.06920 | 1.06920 | 1.07665 | `uniform-grid` 1.00 |
| budget 1x trace | 0.05611 | 1 | cap_holdout | 1337 | not scored: `bruteforce` fits | | | | | | |
| budget 1x trace | 0.05611 | 200 | cap_holdout | 1337 | 1.00000 | `uniform-grid` | 0.96430 | 1.00000 | 0.96057 | 1.07665 | `uniform-grid` 1.00 |
| budget 1x trace | 0.05611 | 3600 | cap_holdout | 1337 | 1.06920 | `flatbvh-sah` | 0.97908 | 1.06920 | 1.06920 | 1.07665 | `uniform-grid` 1.00 |
| budget 10x trace | 0.56113 | 1 | cap_holdout | 1337 | 1.00000 | `uniform-grid` | 0.85420 | 1.00000 | 0.28672 | 1.07665 | `uniform-grid` 1.00 |
| budget 10x trace | 0.56113 | 200 | cap_holdout | 1337 | 1.00000 | `uniform-grid` | 0.96430 | 1.00000 | 0.96057 | 1.07665 | `uniform-grid` 1.00 |
| budget 10x trace | 0.56113 | 3600 | cap_holdout | 1337 | 1.06920 | `flatbvh-sah` | 0.97908 | 1.06920 | 1.06920 | 1.07665 | `uniform-grid` 1.00 |
| budget 0.1x trace | 0.00561 | 1 | cap_holdout | 7 | not scored: nothing fits | | | | | | |
| budget 0.1x trace | 0.00561 | 200 | cap_holdout | 7 | 1.00000 | `uniform-grid` | 0.99580 | 1.00000 | 0.96057 | 1.07665 | `uniform-grid` 1.00 |
| budget 0.1x trace | 0.00561 | 3600 | cap_holdout | 7 | 1.00000 | `flatbvh-sah` | 0.97908 | 1.06920 | 1.00000 | 1.00000 | `flatbvh-sah` 1.00 |
| budget 1x trace | 0.05611 | 1 | cap_holdout | 7 | not scored: `bruteforce` fits | | | | | | |
| budget 1x trace | 0.05611 | 200 | cap_holdout | 7 | 0.98653 | `uniform-grid` | 0.96430 | 1.00000 | 0.94763 | 1.01387 | `flatbvh-sah` 0.39, `uniform-grid` 0.61 |
| budget 1x trace | 0.05611 | 3600 | cap_holdout | 7 | 1.00000 | `flatbvh-sah` | 0.97908 | 1.06920 | 1.00000 | 1.00000 | `flatbvh-sah` 1.00 |
| budget 10x trace | 0.56113 | 1 | cap_holdout | 7 | 1.00000 | `uniform-grid` | 0.85420 | 1.00000 | 0.28672 | 1.07665 | `uniform-grid` 1.00 |
| budget 10x trace | 0.56113 | 200 | cap_holdout | 7 | 0.98653 | `uniform-grid` | 0.96430 | 1.00000 | 0.94763 | 1.01387 | `flatbvh-sah` 0.39, `uniform-grid` 0.61 |
| budget 10x trace | 0.56113 | 3600 | cap_holdout | 7 | 1.00000 | `flatbvh-sah` | 0.97908 | 1.06920 | 1.00000 | 1.00000 | `flatbvh-sah` 1.00 |

## Measured on a machine that passed the preflight

Time per composite unit used by the gate: 16.356 ns (the median of the column below). One thread, the uncounted kernel. A build holds the structure's own build and its translation to the counted form.

| entrant | build ms, median | build ms, spread | trace ns per composite unit |
|---|---:|---:|---:|
| `bruteforce` | 0.0152 | 0.0126 - 0.0153 | 14.828 |
| `bvh-index` | 2.2943 | 2.2887 - 2.4030 | 16.541 |
| `tinybvh` | 2.4150 | 2.4123 - 2.4658 | 17.013 |
| `flatbvh-sah` | 1.8054 | 1.8031 - 1.8274 | 16.356 |
| `uniform-grid` | 0.4748 | 0.4734 - 0.4785 | 25.023 |
| `rtree` | 16.8505 | 16.8269 - 16.8578 | 15.350 |
| `pca-oriented` | 1.5494 | 1.5353 - 1.5764 | 15.846 |

## What this does not say

- Memory of the structures: **not measured**. nosp_structsel records none, and no number stands in for it (rule 9). It is in no frame time.
- An orbit view is not a path. A cell charges a view's own trace for the whole residency; idea 45 is where a path is traced.
- A frame is one view's ray grid. More rays per frame scale the trace and not the build, so the same residency weighs a build less.
- A timed structure is traversed by the one common kernel, not by its library's own traversal.
