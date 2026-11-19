# Plan: a direction table that picks a structure per view (idea 65)

**Plan Status:** Done 2026-11-08: **FAIL 2/6** (full run 2026-11-08): table / best single 0.948 and 0.859 on the bunny pass; 0.971, 0.997, 0.996 and 0.995 on the dragons fail the <= 0.97 gate.

**Source:** the owner's request of 2026-11-08 and round 10 of `.ignore/owner_decisions.md`. Backlog: `structure-bucket-table-idea` in `.ignore/todo/todo.md`. Folder: `playground/65_structure_bucket_table/`.

## 1. Why

Idea 14 measured every structure on every view. Picking the cheapest per view is worth up to 5.693 % on the bunny, but that is a ceiling found by trying everything, and no selector reached it (ideas 40, 44, 45 and 46 failed). Idea 57 switched between cached trees by camera direction with no inference, at 0.983 to 0.993 x SAH. This idea merges the two: a table that picks a whole structure from the view direction, with no model and no per-view rebuild, tested on the bunny and on two dragons.

## 2. Gate (declared before any code or run)

For every mesh (bunny, dragon_res4, dragon_res3) and every split (interleaved, cap_holdout): pooled table cost / pooled best-single-structure cost on the held-out views <= 0.97.

GateSpec: every `mesh x split`, at least 6 units, `ratio_vs_best_single <= 0.97`. The threshold is in `configs/table.json` and does not move after the first full run.

## 3. Recipe (fixed before any run)

| Item | Value |
|---|---|
| Poses | `nosp_datagen --dump-poses`, 1000 directions x 6 shells, from each mesh's own bounds |
| Counting | `nosp_structsel`, 64 x 64 rays, bucket 8, depth 12, bins 16, Ct 1.0, Ci 1.2 |
| Entrants | bruteforce, bvh-index, tinybvh, flatbvh-sah, uniform-grid, rtree, pca-oriented |
| Folds | idea 46's `split_views`: interleaved, cap_holdout |
| Table | cube map, 6 x 4 x 4 = 96 cells; each cell keeps the entrant with the lowest pooled composite over its training views, across all shells; an empty cell uses the nearest filled cell |
| Best single | lowest pooled composite over the same training views |
| CI | percentile bootstrap over whole directions, 10000 resamples (reported) |

No C++ is added. `table_core.py` is this idea's own. It reuses idea 46's `selector_core` and idea 56's `classifier_core` by import, and edits neither.

## 4. Reported, not gated

Table / SAH, per-view ceiling / best single, the CI, the entrants used and the empty cells. A time-priced reading exists only for the bunny, from idea 55's recorded per-structure times: `spp_build_timer` has no mesh option, so the dragons are reported as not timed.

## 5. Risks

- The bar of 3 % is close to the bunny's 5.7 % ceiling, and a table can only reach part of a ceiling.
- The cap_holdout directions lie outside the training region, so those cells use a neighbour's entry.
- The baseline is one of the table's own choices. Integrity is expected to say REVIEW (baseline nested).

## 6. Execution log

| mesh | split | best single | table / best single [95 % CI] | gate | table / SAH | per-view ceiling / best single |
|---|---|---|---:|---|---:|---:|
| bunny | interleaved | tinybvh | 0.94842 [0.93643, 0.95937] | pass | 0.89293 | 0.94294 |
| bunny | cap_holdout | uniform-grid | 0.85882 [0.85178, 0.86560] | pass | 0.93423 | 0.85879 |
| dragon_res4 | interleaved | tinybvh | 0.97127 [0.96402, 0.97824] | fail | 0.93467 | 0.96499 |
| dragon_res4 | cap_holdout | tinybvh | 0.99726 [0.99624, 0.99817] | fail | 0.97444 | 0.99655 |
| dragon_res3 | interleaved | tinybvh | 0.99610 [0.99448, 0.99747] | fail | 0.78477 | 0.99002 |
| dragon_res3 | cap_holdout | tinybvh | 0.99456 [0.99326, 0.99578] | fail | 0.81103 | 0.99339 |

Old verdict: none. New verdict: **FAIL 2/6**, `playground/_output/65_structure_bucket_table/full/verdict.json`. Final: not to be re-run for a different result. Time-priced bunny reading (reported, not gated): 1.18074 interleaved, 0.54748 cap_holdout.

Reading it: the bunny's cap_holdout pass comes from the best single structure being uniform-grid, which the counted cost flatters (idea 55's audit: a grid unit costs about 1.5 x a BVH unit). The large table / SAH gains on dragon_res3 are suspect: nosp_structsel uses depth 12 with bucket 8, and 2^12 x 8 = 32768 is below dragon_res3's 47794 triangles, so the flatbvh-sah baseline cannot reach its leaf size there. Inferred, not measured. [ambigious] [need revision]
