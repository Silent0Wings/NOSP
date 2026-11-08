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
| budget 0.1x trace | 1.00045 | 12 | 6 | 1.00019 |
| budget 1x trace | 1.00045 | 18 | 0 | 1.00019 |
| budget 10x trace | 1.00045 | 18 | 0 | 1.00817 |

policy / SAH (flatbvh-sah; reported, not gated): budget 0.1x trace: time 0.8867-0.9365, trace 0.8893-0.9357; budget 1x trace: time 0.4581-0.9365, trace 0.8893-1.0878; budget 10x trace: time 0.4581-0.9365, trace 0.8893-1.0878.

## Which residency set each row

The worst scored ratio at each residency; nan means no cell of it was scored. The rebuild-every-frame column charges a whole build to one frame. Whether that column should decide a budget is part of the reading the owner has to confirm.

| budget | 1 frames | 200 frames | 3600 frames |
|---|---:|---:|---:|
| budget 0.1x trace | nan | 0.99616 | 1.00045 |
| budget 1x trace | 1.00000 | 0.99616 | 1.00045 |
| budget 10x trace | 1.00000 | 0.99616 | 1.00045 |

## What each cell measured

Ratios of pooled frame times, trace plus amortized build. `oracle` picks on the measured front. `train best` is the single structure the training views would have chosen. SAH is the `flatbvh-sah` entrant, and none of it decides anything.

| budget | budget ms | residency | split | seed | policy / best single (GATE) | best single | oracle / best single | train best / best single | policy / SAH, time | policy / SAH, trace only | picks |
|---|---:|---:|---|---:|---:|---|---:|---:|---:|---:|---|
| budget 0.1x trace | 0.06445 | 1 | interleaved | 1337 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06445 | 200 | interleaved | 1337 | 0.94145 | `uniform-grid` | 0.94036 | 1.00000 | 0.88666 | 0.88984 | `tinybvh` 0.34, `uniform-grid` 0.66 |
| budget 0.1x trace | 0.06445 | 3600 | interleaved | 1337 | 0.94417 | `tinybvh` | 0.94266 | 1.00000 | 0.88922 | 0.88927 | `bvh-index` 0.01, `tinybvh` 0.49, `flatbvh-sah` 0.01, `uniform-grid` 0.49 |
| budget 1x trace | 0.64453 | 1 | interleaved | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.45810 | 0.95056 | `uniform-grid` 1.00 |
| budget 1x trace | 0.64453 | 200 | interleaved | 1337 | 0.94145 | `uniform-grid` | 0.94036 | 1.00000 | 0.88666 | 0.88984 | `tinybvh` 0.34, `uniform-grid` 0.66 |
| budget 1x trace | 0.64453 | 3600 | interleaved | 1337 | 0.94417 | `tinybvh` | 0.94266 | 1.00000 | 0.88922 | 0.88927 | `bvh-index` 0.01, `tinybvh` 0.49, `flatbvh-sah` 0.01, `uniform-grid` 0.49 |
| budget 10x trace | 6.44530 | 1 | interleaved | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.45810 | 0.95056 | `uniform-grid` 1.00 |
| budget 10x trace | 6.44530 | 200 | interleaved | 1337 | 0.94145 | `uniform-grid` | 0.94036 | 1.00000 | 0.88666 | 0.88984 | `tinybvh` 0.34, `uniform-grid` 0.66 |
| budget 10x trace | 6.44530 | 3600 | interleaved | 1337 | 0.94417 | `tinybvh` | 0.94266 | 1.00000 | 0.88922 | 0.88927 | `bvh-index` 0.01, `tinybvh` 0.49, `flatbvh-sah` 0.01, `uniform-grid` 0.49 |
| budget 0.1x trace | 0.06445 | 1 | interleaved | 7 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06445 | 200 | interleaved | 7 | 0.94159 | `uniform-grid` | 0.94036 | 1.00000 | 0.88680 | 0.88953 | `tinybvh` 0.37, `uniform-grid` 0.63 |
| budget 0.1x trace | 0.06445 | 3600 | interleaved | 7 | 0.94425 | `tinybvh` | 0.94266 | 1.00000 | 0.88929 | 0.88925 | `bvh-index` 0.00, `tinybvh` 0.61, `flatbvh-sah` 0.00, `uniform-grid` 0.39 |
| budget 1x trace | 0.64453 | 1 | interleaved | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.45810 | 0.95056 | `uniform-grid` 1.00 |
| budget 1x trace | 0.64453 | 200 | interleaved | 7 | 0.94159 | `uniform-grid` | 0.94036 | 1.00000 | 0.88680 | 0.88953 | `tinybvh` 0.37, `uniform-grid` 0.63 |
| budget 1x trace | 0.64453 | 3600 | interleaved | 7 | 0.94425 | `tinybvh` | 0.94266 | 1.00000 | 0.88929 | 0.88925 | `bvh-index` 0.00, `tinybvh` 0.61, `flatbvh-sah` 0.00, `uniform-grid` 0.39 |
| budget 10x trace | 6.44530 | 1 | interleaved | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.45810 | 0.95056 | `uniform-grid` 1.00 |
| budget 10x trace | 6.44530 | 200 | interleaved | 7 | 0.94159 | `uniform-grid` | 0.94036 | 1.00000 | 0.88680 | 0.88953 | `tinybvh` 0.37, `uniform-grid` 0.63 |
| budget 10x trace | 6.44530 | 3600 | interleaved | 7 | 0.94425 | `tinybvh` | 0.94266 | 1.00000 | 0.88929 | 0.88925 | `bvh-index` 0.00, `tinybvh` 0.61, `flatbvh-sah` 0.00, `uniform-grid` 0.39 |
| budget 0.1x trace | 0.06445 | 1 | interleaved | 42 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06445 | 200 | interleaved | 42 | 0.94245 | `uniform-grid` | 0.94036 | 1.00000 | 0.88760 | 0.89065 | `tinybvh` 0.35, `uniform-grid` 0.65 |
| budget 0.1x trace | 0.06445 | 3600 | interleaved | 42 | 0.94491 | `tinybvh` | 0.94266 | 1.00000 | 0.88992 | 0.88993 | `bvh-index` 0.05, `tinybvh` 0.50, `flatbvh-sah` 0.01, `uniform-grid` 0.44 |
| budget 1x trace | 0.64453 | 1 | interleaved | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.45810 | 0.95056 | `uniform-grid` 1.00 |
| budget 1x trace | 0.64453 | 200 | interleaved | 42 | 0.94245 | `uniform-grid` | 0.94036 | 1.00000 | 0.88760 | 0.89065 | `tinybvh` 0.35, `uniform-grid` 0.65 |
| budget 1x trace | 0.64453 | 3600 | interleaved | 42 | 0.94491 | `tinybvh` | 0.94266 | 1.00000 | 0.88992 | 0.88993 | `bvh-index` 0.05, `tinybvh` 0.50, `flatbvh-sah` 0.01, `uniform-grid` 0.44 |
| budget 10x trace | 6.44530 | 1 | interleaved | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.45810 | 0.95056 | `uniform-grid` 1.00 |
| budget 10x trace | 6.44530 | 200 | interleaved | 42 | 0.94245 | `uniform-grid` | 0.94036 | 1.00000 | 0.88760 | 0.89065 | `tinybvh` 0.35, `uniform-grid` 0.65 |
| budget 10x trace | 6.44530 | 3600 | interleaved | 42 | 0.94491 | `tinybvh` | 0.94266 | 1.00000 | 0.88992 | 0.88993 | `bvh-index` 0.05, `tinybvh` 0.50, `flatbvh-sah` 0.01, `uniform-grid` 0.44 |
| budget 0.1x trace | 0.06405 | 1 | cap_holdout | 1337 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06405 | 200 | cap_holdout | 1337 | 0.99616 | `tinybvh` | 0.99571 | 1.14533 | 0.93654 | 0.93569 | `bvh-index` 0.01, `tinybvh` 0.65, `uniform-grid` 0.34 |
| budget 0.1x trace | 0.06405 | 3600 | cap_holdout | 1337 | 1.00045 | `tinybvh` | 0.99993 | 1.16331 | 0.93499 | 0.93471 | `bvh-index` 0.01, `tinybvh` 0.92, `uniform-grid` 0.07 |
| budget 1x trace | 0.64050 | 1 | cap_holdout | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.48844 | 1.08781 | `uniform-grid` 1.00 |
| budget 1x trace | 0.64050 | 200 | cap_holdout | 1337 | 0.99616 | `tinybvh` | 0.99571 | 1.14533 | 0.93654 | 0.93569 | `bvh-index` 0.01, `tinybvh` 0.65, `uniform-grid` 0.34 |
| budget 1x trace | 0.64050 | 3600 | cap_holdout | 1337 | 1.00045 | `tinybvh` | 0.99993 | 1.16331 | 0.93499 | 0.93471 | `bvh-index` 0.01, `tinybvh` 0.92, `uniform-grid` 0.07 |
| budget 10x trace | 6.40502 | 1 | cap_holdout | 1337 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.48844 | 1.08781 | `uniform-grid` 1.00 |
| budget 10x trace | 6.40502 | 200 | cap_holdout | 1337 | 0.99616 | `tinybvh` | 0.99571 | 1.14533 | 0.93654 | 0.93569 | `bvh-index` 0.01, `tinybvh` 0.65, `uniform-grid` 0.34 |
| budget 10x trace | 6.40502 | 3600 | cap_holdout | 1337 | 1.00045 | `tinybvh` | 0.99993 | 1.16331 | 0.93499 | 0.93471 | `bvh-index` 0.01, `tinybvh` 0.92, `uniform-grid` 0.07 |
| budget 0.1x trace | 0.06405 | 1 | cap_holdout | 7 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06405 | 200 | cap_holdout | 7 | 0.99586 | `tinybvh` | 0.99571 | 1.14533 | 0.93626 | 0.93537 | `tinybvh` 0.66, `flatbvh-sah` 0.01, `uniform-grid` 0.33 |
| budget 0.1x trace | 0.06405 | 3600 | cap_holdout | 7 | 1.00008 | `tinybvh` | 0.99993 | 1.16331 | 0.93464 | 0.93435 | `bvh-index` 0.01, `tinybvh` 0.85, `flatbvh-sah` 0.14, `uniform-grid` 0.00 |
| budget 1x trace | 0.64050 | 1 | cap_holdout | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.48844 | 1.08781 | `uniform-grid` 1.00 |
| budget 1x trace | 0.64050 | 200 | cap_holdout | 7 | 0.99586 | `tinybvh` | 0.99571 | 1.14533 | 0.93626 | 0.93537 | `tinybvh` 0.66, `flatbvh-sah` 0.01, `uniform-grid` 0.33 |
| budget 1x trace | 0.64050 | 3600 | cap_holdout | 7 | 1.00008 | `tinybvh` | 0.99993 | 1.16331 | 0.93464 | 0.93435 | `bvh-index` 0.01, `tinybvh` 0.85, `flatbvh-sah` 0.14, `uniform-grid` 0.00 |
| budget 10x trace | 6.40502 | 1 | cap_holdout | 7 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.48844 | 1.08781 | `uniform-grid` 1.00 |
| budget 10x trace | 6.40502 | 200 | cap_holdout | 7 | 0.99586 | `tinybvh` | 0.99571 | 1.14533 | 0.93626 | 0.93537 | `tinybvh` 0.66, `flatbvh-sah` 0.01, `uniform-grid` 0.33 |
| budget 10x trace | 6.40502 | 3600 | cap_holdout | 7 | 1.00008 | `tinybvh` | 0.99993 | 1.16331 | 0.93464 | 0.93435 | `bvh-index` 0.01, `tinybvh` 0.85, `flatbvh-sah` 0.14, `uniform-grid` 0.00 |
| budget 0.1x trace | 0.06405 | 1 | cap_holdout | 42 | not scored: `bruteforce` fits | | | | | | |
| budget 0.1x trace | 0.06405 | 200 | cap_holdout | 42 | 0.99579 | `tinybvh` | 0.99571 | 1.14533 | 0.93619 | 0.93525 | `tinybvh` 0.67, `uniform-grid` 0.33 |
| budget 0.1x trace | 0.06405 | 3600 | cap_holdout | 42 | 1.00004 | `tinybvh` | 0.99993 | 1.16331 | 0.93460 | 0.93427 | `bvh-index` 0.06, `tinybvh` 0.94 |
| budget 1x trace | 0.64050 | 1 | cap_holdout | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.48844 | 1.08781 | `uniform-grid` 1.00 |
| budget 1x trace | 0.64050 | 200 | cap_holdout | 42 | 0.99579 | `tinybvh` | 0.99571 | 1.14533 | 0.93619 | 0.93525 | `tinybvh` 0.67, `uniform-grid` 0.33 |
| budget 1x trace | 0.64050 | 3600 | cap_holdout | 42 | 1.00004 | `tinybvh` | 0.99993 | 1.16331 | 0.93460 | 0.93427 | `bvh-index` 0.06, `tinybvh` 0.94 |
| budget 10x trace | 6.40502 | 1 | cap_holdout | 42 | 1.00000 | `uniform-grid` | 1.00000 | 1.00000 | 0.48844 | 1.08781 | `uniform-grid` 1.00 |
| budget 10x trace | 6.40502 | 200 | cap_holdout | 42 | 0.99579 | `tinybvh` | 0.99571 | 1.14533 | 0.93619 | 0.93525 | `tinybvh` 0.67, `uniform-grid` 0.33 |
| budget 10x trace | 6.40502 | 3600 | cap_holdout | 42 | 1.00004 | `tinybvh` | 0.99993 | 1.16331 | 0.93460 | 0.93427 | `bvh-index` 0.06, `tinybvh` 0.94 |

## Measured on a machine that passed the preflight

Time per composite unit used by the gate: 11.836 ns (the median of the column below). One thread, the uncounted kernel. A build holds the structure's own build and its translation to the counted form.

| entrant | build ms, median | build ms, spread | trace ns per composite unit |
|---|---:|---:|---:|
| `bruteforce` | 0.0091 | 0.0066 - 0.0171 | 12.567 |
| `bvh-index` | 2.3221 | 2.0204 - 2.4397 | 11.836 |
| `tinybvh` | 2.4496 | 2.3001 - 2.6230 | 11.509 |
| `flatbvh-sah` | 1.7831 | 1.5996 - 1.8262 | 11.749 |
| `uniform-grid` | 0.4794 | 0.4162 - 0.5029 | 18.054 |
| `rtree` | 17.2320 | 16.4299 - 17.3980 | 12.513 |
| `pca-oriented` | 1.5229 | 1.3927 - 1.5634 | 11.237 |

## What this does not say

- Memory of the structures: **not measured**. nosp_structsel records none, and no number stands in for it (rule 9). It is in no frame time.
- An orbit view is not a path. A cell charges a view's own trace for the whole residency; idea 45 is where a path is traced.
- A frame is one view's ray grid. More rays per frame scale the trace and not the build, so the same residency weighs a build less.
- A timed structure is traversed by the one common kernel, not by its library's own traversal.
