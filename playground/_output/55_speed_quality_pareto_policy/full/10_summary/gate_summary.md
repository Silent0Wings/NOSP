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
| budget 0.1x trace | 0.99754 | 12 | 6 | 0.99437 |
| budget 1x trace | 1.00000 | 18 | 0 | 1.00000 |
| budget 10x trace | 1.00000 | 18 | 0 | 1.00601 |

policy / SAH (flatbvh-sah; reported, not gated): budget 0.1x trace: time 0.9068-0.9975, trace 0.9112-0.9996; budget 1x trace: time 0.4654-0.9975, trace 0.9112-1.0878; budget 10x trace: time 0.4654-0.9975, trace 0.9112-1.0878.

## Which residency set each row

The worst scored ratio at each residency; nan means no cell of it was scored. The rebuild-every-frame column charges a whole build to one frame. Whether that column should decide a budget is part of the reading the owner has to confirm.

| budget | 1 frames | 200 frames | 3600 frames |
|---|---:|---:|---:|
| budget 0.1x trace | nan | 0.99526 | 0.99754 |
| budget 1x trace | 1.00000 | 0.99526 | 0.99754 |
| budget 10x trace | 1.00000 | 0.99526 | 0.99754 |

## What each cell measured

Ratios of pooled frame times, trace plus amortized build. `oracle` picks on the measured front. `train best` is the single structure the training views would have chosen. SAH is the `flatbvh-sah` entrant, and none of it decides anything.

| budget | budget ms | residency | split | seed | policy / best single (GATE) | best single | oracle / best single | train best / best single | policy / SAH, time | policy / SAH, trace only | picks |
|---|---:|---:|---|---:|---:|---|---:|---:|---:|---:|---|
| budget 0.1x trace | 0.06859 | 1 | interleaved | 1337 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06859 | 200 | interleaved | 1337 | 0.96283 | `uniform-grid` | 0.96028 | 1.00000 | 0.90730 | 0.91238 | `tinybvh` 0.08, `flatbvh-sah` 0.19, `uniform-grid` 0.73 |
| budget 0.1x trace | 0.06859 | 3600 | interleaved | 1337 | 0.95985 | `uniform-grid` | 0.95679 | 1.00000 | 0.91195 | 0.91213 | `tinybvh` 0.18, `flatbvh-sah` 0.25, `uniform-grid` 0.56 |
| budget 1x trace | 0.68586 | 1 | interleaved | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.46537 | 0.95056 | `uniform-grid` 1.00 |
| budget 1x trace | 0.68586 | 200 | interleaved | 1337 | 0.96283 | `uniform-grid` | 0.96028 | 1.00000 | 0.90730 | 0.91238 | `tinybvh` 0.08, `flatbvh-sah` 0.19, `uniform-grid` 0.73 |
| budget 1x trace | 0.68586 | 3600 | interleaved | 1337 | 0.95985 | `uniform-grid` | 0.95679 | 1.00000 | 0.91195 | 0.91213 | `tinybvh` 0.18, `flatbvh-sah` 0.25, `uniform-grid` 0.56 |
| budget 10x trace | 6.85858 | 1 | interleaved | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.46537 | 0.95056 | `uniform-grid` 1.00 |
| budget 10x trace | 6.85858 | 200 | interleaved | 1337 | 0.96283 | `uniform-grid` | 0.96028 | 1.00000 | 0.90730 | 0.91238 | `tinybvh` 0.08, `flatbvh-sah` 0.19, `uniform-grid` 0.73 |
| budget 10x trace | 6.85858 | 3600 | interleaved | 1337 | 0.95985 | `uniform-grid` | 0.95679 | 1.00000 | 0.91195 | 0.91213 | `tinybvh` 0.18, `flatbvh-sah` 0.25, `uniform-grid` 0.56 |
| budget 0.1x trace | 0.06859 | 1 | interleaved | 7 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06859 | 200 | interleaved | 7 | 0.96235 | `uniform-grid` | 0.96028 | 1.00000 | 0.90684 | 0.91191 | `tinybvh` 0.09, `flatbvh-sah` 0.17, `uniform-grid` 0.74 |
| budget 0.1x trace | 0.06859 | 3600 | interleaved | 7 | 0.95882 | `uniform-grid` | 0.95679 | 1.00000 | 0.91097 | 0.91119 | `bvh-index` 0.00, `tinybvh` 0.13, `flatbvh-sah` 0.23, `uniform-grid` 0.63 |
| budget 1x trace | 0.68586 | 1 | interleaved | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.46537 | 0.95056 | `uniform-grid` 1.00 |
| budget 1x trace | 0.68586 | 200 | interleaved | 7 | 0.96235 | `uniform-grid` | 0.96028 | 1.00000 | 0.90684 | 0.91191 | `tinybvh` 0.09, `flatbvh-sah` 0.17, `uniform-grid` 0.74 |
| budget 1x trace | 0.68586 | 3600 | interleaved | 7 | 0.95882 | `uniform-grid` | 0.95679 | 1.00000 | 0.91097 | 0.91119 | `bvh-index` 0.00, `tinybvh` 0.13, `flatbvh-sah` 0.23, `uniform-grid` 0.63 |
| budget 10x trace | 6.85858 | 1 | interleaved | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.46537 | 0.95056 | `uniform-grid` 1.00 |
| budget 10x trace | 6.85858 | 200 | interleaved | 7 | 0.96235 | `uniform-grid` | 0.96028 | 1.00000 | 0.90684 | 0.91191 | `tinybvh` 0.09, `flatbvh-sah` 0.17, `uniform-grid` 0.74 |
| budget 10x trace | 6.85858 | 3600 | interleaved | 7 | 0.95882 | `uniform-grid` | 0.95679 | 1.00000 | 0.91097 | 0.91119 | `bvh-index` 0.00, `tinybvh` 0.13, `flatbvh-sah` 0.23, `uniform-grid` 0.63 |
| budget 0.1x trace | 0.06859 | 1 | interleaved | 42 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06859 | 200 | interleaved | 42 | 0.96286 | `uniform-grid` | 0.96028 | 1.00000 | 0.90732 | 0.91218 | `tinybvh` 0.10, `flatbvh-sah` 0.18, `uniform-grid` 0.72 |
| budget 0.1x trace | 0.06859 | 3600 | interleaved | 42 | 0.95945 | `uniform-grid` | 0.95679 | 1.00000 | 0.91157 | 0.91172 | `tinybvh` 0.19, `flatbvh-sah` 0.29, `uniform-grid` 0.52 |
| budget 1x trace | 0.68586 | 1 | interleaved | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.46537 | 0.95056 | `uniform-grid` 1.00 |
| budget 1x trace | 0.68586 | 200 | interleaved | 42 | 0.96286 | `uniform-grid` | 0.96028 | 1.00000 | 0.90732 | 0.91218 | `tinybvh` 0.10, `flatbvh-sah` 0.18, `uniform-grid` 0.72 |
| budget 1x trace | 0.68586 | 3600 | interleaved | 42 | 0.95945 | `uniform-grid` | 0.95679 | 1.00000 | 0.91157 | 0.91172 | `tinybvh` 0.19, `flatbvh-sah` 0.29, `uniform-grid` 0.52 |
| budget 10x trace | 6.85858 | 1 | interleaved | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.46537 | 0.95056 | `uniform-grid` 1.00 |
| budget 10x trace | 6.85858 | 200 | interleaved | 42 | 0.96286 | `uniform-grid` | 0.96028 | 1.00000 | 0.90732 | 0.91218 | `tinybvh` 0.10, `flatbvh-sah` 0.18, `uniform-grid` 0.72 |
| budget 10x trace | 6.85858 | 3600 | interleaved | 42 | 0.95945 | `uniform-grid` | 0.95679 | 1.00000 | 0.91157 | 0.91172 | `tinybvh` 0.19, `flatbvh-sah` 0.29, `uniform-grid` 0.52 |
| budget 0.1x trace | 0.06749 | 1 | cap_holdout | 1337 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06749 | 200 | cap_holdout | 1337 | 0.99376 | `flatbvh-sah` | 0.98500 | 1.07744 | 0.99376 | 0.99775 | `tinybvh` 0.07, `flatbvh-sah` 0.46, `uniform-grid` 0.47 |
| budget 0.1x trace | 0.06749 | 3600 | cap_holdout | 1337 | 0.99576 | `flatbvh-sah` | 0.98706 | 1.08723 | 0.99576 | 0.99573 | `bvh-index` 0.04, `tinybvh` 0.16, `flatbvh-sah` 0.76, `uniform-grid` 0.05 |
| budget 1x trace | 0.67486 | 1 | cap_holdout | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.49728 | 1.08781 | `uniform-grid` 1.00 |
| budget 1x trace | 0.67486 | 200 | cap_holdout | 1337 | 0.99376 | `flatbvh-sah` | 0.98500 | 1.07744 | 0.99376 | 0.99775 | `tinybvh` 0.07, `flatbvh-sah` 0.46, `uniform-grid` 0.47 |
| budget 1x trace | 0.67486 | 3600 | cap_holdout | 1337 | 0.99576 | `flatbvh-sah` | 0.98706 | 1.08723 | 0.99576 | 0.99573 | `bvh-index` 0.04, `tinybvh` 0.16, `flatbvh-sah` 0.76, `uniform-grid` 0.05 |
| budget 10x trace | 6.74862 | 1 | cap_holdout | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.49728 | 1.08781 | `uniform-grid` 1.00 |
| budget 10x trace | 6.74862 | 200 | cap_holdout | 1337 | 0.99376 | `flatbvh-sah` | 0.98500 | 1.07744 | 0.99376 | 0.99775 | `tinybvh` 0.07, `flatbvh-sah` 0.46, `uniform-grid` 0.47 |
| budget 10x trace | 6.74862 | 3600 | cap_holdout | 1337 | 0.99576 | `flatbvh-sah` | 0.98706 | 1.08723 | 0.99576 | 0.99573 | `bvh-index` 0.04, `tinybvh` 0.16, `flatbvh-sah` 0.76, `uniform-grid` 0.05 |
| budget 0.1x trace | 0.06749 | 1 | cap_holdout | 7 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06749 | 200 | cap_holdout | 7 | 0.99405 | `flatbvh-sah` | 0.98500 | 1.07744 | 0.99405 | 0.99790 | `tinybvh` 0.08, `flatbvh-sah` 0.47, `uniform-grid` 0.46 |
| budget 0.1x trace | 0.06749 | 3600 | cap_holdout | 7 | 0.99617 | `flatbvh-sah` | 0.98706 | 1.08723 | 0.99617 | 0.99623 | `bvh-index` 0.00, `tinybvh` 0.12, `flatbvh-sah` 0.70, `uniform-grid` 0.18 |
| budget 1x trace | 0.67486 | 1 | cap_holdout | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.49728 | 1.08781 | `uniform-grid` 1.00 |
| budget 1x trace | 0.67486 | 200 | cap_holdout | 7 | 0.99405 | `flatbvh-sah` | 0.98500 | 1.07744 | 0.99405 | 0.99790 | `tinybvh` 0.08, `flatbvh-sah` 0.47, `uniform-grid` 0.46 |
| budget 1x trace | 0.67486 | 3600 | cap_holdout | 7 | 0.99617 | `flatbvh-sah` | 0.98706 | 1.08723 | 0.99617 | 0.99623 | `bvh-index` 0.00, `tinybvh` 0.12, `flatbvh-sah` 0.70, `uniform-grid` 0.18 |
| budget 10x trace | 6.74862 | 1 | cap_holdout | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.49728 | 1.08781 | `uniform-grid` 1.00 |
| budget 10x trace | 6.74862 | 200 | cap_holdout | 7 | 0.99405 | `flatbvh-sah` | 0.98500 | 1.07744 | 0.99405 | 0.99790 | `tinybvh` 0.08, `flatbvh-sah` 0.47, `uniform-grid` 0.46 |
| budget 10x trace | 6.74862 | 3600 | cap_holdout | 7 | 0.99617 | `flatbvh-sah` | 0.98706 | 1.08723 | 0.99617 | 0.99623 | `bvh-index` 0.00, `tinybvh` 0.12, `flatbvh-sah` 0.70, `uniform-grid` 0.18 |
| budget 0.1x trace | 0.06749 | 1 | cap_holdout | 42 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06749 | 200 | cap_holdout | 42 | 0.99526 | `flatbvh-sah` | 0.98500 | 1.07744 | 0.99526 | 0.99955 | `tinybvh` 0.03, `flatbvh-sah` 0.49, `uniform-grid` 0.48 |
| budget 0.1x trace | 0.06749 | 3600 | cap_holdout | 42 | 0.99754 | `flatbvh-sah` | 0.98706 | 1.08723 | 0.99754 | 0.99765 | `tinybvh` 0.09, `flatbvh-sah` 0.66, `uniform-grid` 0.25 |
| budget 1x trace | 0.67486 | 1 | cap_holdout | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.49728 | 1.08781 | `uniform-grid` 1.00 |
| budget 1x trace | 0.67486 | 200 | cap_holdout | 42 | 0.99526 | `flatbvh-sah` | 0.98500 | 1.07744 | 0.99526 | 0.99955 | `tinybvh` 0.03, `flatbvh-sah` 0.49, `uniform-grid` 0.48 |
| budget 1x trace | 0.67486 | 3600 | cap_holdout | 42 | 0.99754 | `flatbvh-sah` | 0.98706 | 1.08723 | 0.99754 | 0.99765 | `tinybvh` 0.09, `flatbvh-sah` 0.66, `uniform-grid` 0.25 |
| budget 10x trace | 6.74862 | 1 | cap_holdout | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.49728 | 1.08781 | `uniform-grid` 1.00 |
| budget 10x trace | 6.74862 | 200 | cap_holdout | 42 | 0.99526 | `flatbvh-sah` | 0.98500 | 1.07744 | 0.99526 | 0.99955 | `tinybvh` 0.03, `flatbvh-sah` 0.49, `uniform-grid` 0.48 |
| budget 10x trace | 6.74862 | 3600 | cap_holdout | 42 | 0.99754 | `flatbvh-sah` | 0.98706 | 1.08723 | 0.99754 | 0.99765 | `tinybvh` 0.09, `flatbvh-sah` 0.66, `uniform-grid` 0.25 |

## Measured on a machine that passed the preflight

Time per composite unit used by the gate: 12.471 ns (the median of the column below). One thread, the uncounted kernel. A build holds the structure's own build and its translation to the counted form.

| entrant | build ms, median | build ms, spread | trace ns per composite unit |
|---|---:|---:|---:|
| `bruteforce` | 0.0140 | 0.0058 - 0.0162 | 12.471 |
| `bvh-index` | 2.3418 | 2.2005 - 2.4580 | 12.818 |
| `tinybvh` | 2.3911 | 2.3144 - 2.5098 | 11.917 |
| `flatbvh-sah` | 1.7601 | 1.6911 - 1.8541 | 12.104 |
| `uniform-grid` | 0.4688 | 0.4385 - 0.5320 | 18.474 |
| `rtree` | 16.7063 | 16.3867 - 22.9416 | 12.746 |
| `pca-oriented` | 1.4948 | 1.4669 - 2.6708 | 11.475 |

## What this does not say

- Memory of the structures: **not measured**. nosp_structsel records none, and no number stands in for it (rule 9). It is in no frame time.
- An orbit view is not a path. A cell charges a view's own trace for the whole residency; idea 45 is where a path is traced.
- A frame is one view's ray grid. More rays per frame scale the trace and not the build, so the same residency weighs a build less.
- A timed structure is traversed by the one common kernel, not by its library's own traversal.
